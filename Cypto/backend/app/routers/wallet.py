from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..deps import Db, StudentUser, Zk
from ..invitations import load_for_claim, record_event, reject_claim
from ..models import Credential, Issuer, utcnow
from ..registry import refresh_root
from ..security import FIELD_SIZE, decrypt_secret, random_field_element
from ..serializers import credential_holder_view, issuer_public, schema_out
from ..zk import TREE_CAPACITY
from .auth import Vault

router = APIRouter(prefix="/api/wallet", tags=["wallet"])


class IdentityIn(BaseModel):
    commitment: str = Field(pattern=r"^[0-9]{1,78}$")
    vault: Vault


class ClaimTokenIn(BaseModel):
    # The invitation token from the emailed link (travels in the body, never the URL).
    token: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


@router.get("/identity")
def get_identity(user: StudentUser) -> dict[str, Any]:
    return {"commitment": user.holder_commitment, "vault": user.vault}


@router.put("/identity")
def set_identity(body: IdentityIn, user: StudentUser) -> dict[str, Any]:
    if user.holder_commitment is not None:
        raise HTTPException(409, "This account already has a wallet identity")
    if int(body.commitment) >= FIELD_SIZE:
        raise HTTPException(422, "Invalid identity commitment")
    user.holder_commitment = body.commitment
    user.vault = body.vault.model_dump()
    return {"commitment": user.holder_commitment, "vault": user.vault}


@router.get("/credentials")
def list_credentials(user: StudentUser, db: Db) -> dict[str, Any]:
    creds = db.scalars(
        select(Credential)
        .where(Credential.holder_id == user.id, Credential.status != "offered")
        .order_by(Credential.claimed_at.desc())
    ).all()
    return {"credentials": [credential_holder_view(c) for c in creds]}


@router.post("/offers/preview")
def preview_offer(body: ClaimTokenIn, user: StudentUser, db: Db) -> dict[str, Any]:
    """What the invited student is about to claim. Only the intended student sees it."""
    inv, offer = load_for_claim(db, user, body.token, claiming=False)
    return {
        "issuer": issuer_public(offer.issuer),
        "schema": schema_out(offer.schema),
        "attributes": offer.attributes,
        "expires_at": credential_holder_view(offer)["expires_at"],
        "invitation_expires_at": inv.expires_at.isoformat(),
    }


@router.post("/offers/claim", status_code=201)
def claim_offer(body: ClaimTokenIn, user: StudentUser, db: Db, zk: Zk) -> dict[str, Any]:
    """Validates the invitation, then performs the original signing step - all in one
    transaction, with the invitation and credential rows locked so that concurrent
    requests cannot both succeed."""
    inv, offer = load_for_claim(db, user, body.token, claiming=True)
    if user.holder_commitment is None:
        raise HTTPException(409, "Set up your wallet identity before claiming credentials")
    # Serialises leaf allocation and root updates for this issuer.
    issuer = db.scalar(select(Issuer).where(Issuer.id == offer.issuer_id).with_for_update())
    assert issuer is not None
    if issuer.status != "APPROVED":
        raise reject_claim(
            db, inv, user, 403,
            "This college is not currently approved to issue credentials", "issuer_not_approved",
        )

    next_leaf = db.scalar(
        select(func.coalesce(func.max(Credential.leaf_index) + 1, 0)).where(
            Credential.issuer_id == issuer.id
        )
    )
    if next_leaf >= TREE_CAPACITY:
        raise HTTPException(409, "This issuer's credential registry is full")

    salt = random_field_element()
    cred_hash = zk.poseidon(
        [
            offer.schema.schema_hash,
            user.holder_commitment,
            *offer.attr_values,
            str(offer.expiry),
            salt,
        ]
    )
    private_key = decrypt_secret(issuer.encrypted_private_key, str(issuer.id))
    offer.signature = zk.sign(private_key, cred_hash)
    offer.salt = salt
    offer.cred_hash = cred_hash
    offer.leaf_index = next_leaf
    offer.holder_id = user.id
    offer.status = "active"
    offer.claimed_at = utcnow()
    inv.used_at = offer.claimed_at
    inv.claimed_by = user.id
    record_event(db, "claim_succeeded", invitation=inv, user=user)
    refresh_root(db, issuer, zk)
    return {"credential": credential_holder_view(offer)}

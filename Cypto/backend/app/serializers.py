from typing import Any

from .encoding import NEVER_EXPIRES, describe_predicate
from .invitations import invitation_out
from .models import (
    Credential,
    CredentialClaimInvitation,
    CredentialSchema,
    Issuer,
    MerchantProfile,
    Presentation,
    User,
    VerificationRequest,
)


def user_out(user: User) -> dict[str, Any]:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "issuer_id": str(user.issuer_id) if user.issuer_id else None,
        "college": (
            {"id": str(user.college.id), "name": user.college.name} if user.college else None
        ),
        "email_verified": user.email_verified_at is not None,
        "has_identity": user.holder_commitment is not None,
        "created_at": user.created_at.isoformat(),
    }


def issuer_public(issuer: Issuer) -> dict[str, Any]:
    return {
        "id": str(issuer.id),
        "name": issuer.name,
        "description": issuer.description,
        "website": issuer.website,
        "pubkey": {"ax": issuer.pubkey_ax, "ay": issuer.pubkey_ay},
    }


def schema_out(schema: CredentialSchema, include_issuer: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": str(schema.id),
        "name": schema.name,
        "description": schema.description,
        "fields": schema.fields,
        "schema_hash": schema.schema_hash,
        "created_at": schema.created_at.isoformat(),
    }
    if include_issuer:
        out["issuer"] = issuer_public(schema.issuer)
    return out


def _expiry_out(expiry: int) -> int | None:
    return None if expiry >= NEVER_EXPIRES else expiry


def credential_issuer_view(
    cred: Credential, invitation: CredentialClaimInvitation | None = None
) -> dict[str, Any]:
    return {
        "id": str(cred.id),
        "schema": {
            "id": str(cred.schema.id),
            "name": cred.schema.name,
            "fields": cred.schema.fields,
        },
        "recipient": cred.recipient,
        "status": cred.status,
        "invitation": invitation_out(invitation) if invitation else None,
        "attributes": cred.attributes,
        "expires_at": _expiry_out(cred.expiry),
        "created_at": cred.created_at.isoformat(),
        "claimed_at": cred.claimed_at.isoformat() if cred.claimed_at else None,
        "revoked_at": cred.revoked_at.isoformat() if cred.revoked_at else None,
        "revocation_reason": cred.revocation_reason,
    }


def credential_holder_view(cred: Credential) -> dict[str, Any]:
    """Everything the holder's browser needs to build a proof."""
    return {
        "id": str(cred.id),
        "status": cred.status,
        "issuer": issuer_public(cred.issuer),
        "schema": schema_out(cred.schema),
        "attributes": cred.attributes,
        "attr_values": cred.attr_values,
        "expiry": cred.expiry,
        "expires_at": _expiry_out(cred.expiry),
        "salt": cred.salt,
        "signature": cred.signature,
        "leaf_index": cred.leaf_index,
        "claimed_at": cred.claimed_at.isoformat() if cred.claimed_at else None,
        "revoked_at": cred.revoked_at.isoformat() if cred.revoked_at else None,
        "revocation_reason": cred.revocation_reason,
    }


def merchant_out(profile: MerchantProfile) -> dict[str, Any]:
    return {
        "id": str(profile.id),
        "business_name": profile.business_name,
        "description": profile.description,
        "email": profile.email,
        "website": profile.website,
        "category": profile.category,
        "status": profile.status,
        "status_reason": profile.status_reason,
        "owner": {"name": profile.owner.name, "email": profile.owner.email},
        "shop_rule_id": str(profile.shop_rule_id) if profile.shop_rule_id else None,
        "student_discount_percent": profile.student_discount_percent,
        "created_at": profile.created_at.isoformat(),
        "updated_at": profile.updated_at.isoformat(),
        "reviewed_at": profile.reviewed_at.isoformat() if profile.reviewed_at else None,
    }


def business_name(owner: User) -> str:
    """What students and receipts show as the requester."""
    profile = owner.merchant_profile
    return profile.business_name if profile else owner.name


def request_public(req: VerificationRequest) -> dict[str, Any]:
    fields = req.schema.fields
    return {
        "id": str(req.id),
        "name": req.name,
        "description": req.description,
        "verifier": business_name(req.verifier),
        "schema": schema_out(req.schema, include_issuer=True),
        "predicates": req.predicates,
        "conditions": [describe_predicate(fields, p) for p in req.predicates],
        "single_use": req.single_use,
        "active": req.active,
        "created_at": req.created_at.isoformat(),
    }


def presentation_out(p: Presentation) -> dict[str, Any]:
    return {
        "id": str(p.id),
        "receipt_code": p.receipt_code,
        "verified_at": p.verified_at.isoformat(),
        # Opaque per-credential tag: lets a verifier spot repeat presentations
        # of the same credential without learning which credential it is.
        "nullifier": p.nullifier,
    }

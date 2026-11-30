"""Endpoints that need no account: the schema catalogue, issuer registries,
and the presentation flow (challenge -> proof -> receipt).

Presentations are deliberately not linked to any user account."""

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, func, select, text

from ..config import get_settings
from ..deps import CurrentUser, Db, Zk
from ..encoding import resolve_bounds
from ..models import (
    Challenge,
    Credential,
    CredentialSchema,
    Issuer,
    Presentation,
    VerificationRequest,
    utcnow,
)
from ..presentations import (
    ProofIn,
    ProofRejected,
    check_shape,
    verify_presentation,
)
from ..registry import tree_leaves
from ..security import new_receipt_code, random_field_element
from ..serializers import business_name, issuer_public, request_public, schema_out
from ..zk import TREE_DEPTH

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/health")
def health(db: Db, zk: Zk) -> dict[str, Any]:
    db.execute(text("select 1"))
    return {"status": "ok", "zk": zk.ping()}


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: Db) -> dict[str, Any]:
    def count(query: Any) -> int:
        return db.scalar(query) or 0

    issuer = db.scalar(select(Issuer).where(Issuer.owner_id == user.id))
    return {
        "wallet_credentials": count(
            select(func.count())
            .select_from(Credential)
            .where(Credential.holder_id == user.id, Credential.status == "active")
        ),
        "is_issuer": issuer is not None,
        "issued_credentials": count(
            select(func.count())
            .select_from(Credential)
            .where(Credential.issuer_id == issuer.id, Credential.status != "offered")
        )
        if issuer
        else 0,
        "pending_offers": count(
            select(func.count())
            .select_from(Credential)
            .where(Credential.issuer_id == issuer.id, Credential.status == "offered")
        )
        if issuer
        else 0,
        "verification_requests": count(
            select(func.count())
            .select_from(VerificationRequest)
            .where(VerificationRequest.verifier_id == user.id)
        ),
        "verified_presentations": count(
            select(func.count())
            .select_from(Presentation)
            .join(VerificationRequest, Presentation.request_id == VerificationRequest.id)
            .where(VerificationRequest.verifier_id == user.id)
        ),
    }


@router.get("/schemas")
def catalogue(
    db: Db, user: CurrentUser, q: str = Query(default="", max_length=100)
) -> dict[str, Any]:
    query = (
        select(CredentialSchema)
        .join(Issuer, CredentialSchema.issuer_id == Issuer.id)
        .where(Issuer.status == "APPROVED")
    )
    term = q.strip()
    if term:
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            CredentialSchema.name.ilike(like, escape="\\") | Issuer.name.ilike(like, escape="\\")
        )
    schemas = db.scalars(query.order_by(Issuer.name, CredentialSchema.name).limit(100)).all()
    return {"schemas": [schema_out(s, include_issuer=True) for s in schemas]}


@router.get("/issuers/{issuer_id}/tree")
def issuer_tree(issuer_id: uuid.UUID, db: Db) -> dict[str, Any]:
    """The issuer's public registry. Holders download all leaves and build their
    Merkle path locally, so the server never learns which credential is used."""
    issuer = db.get(Issuer, issuer_id)
    if issuer is None:
        raise HTTPException(404, "Issuer not found")
    return {
        "issuer": issuer_public(issuer),
        "depth": TREE_DEPTH,
        "root": issuer.tree_root,
        "leaves": tree_leaves(db, issuer.id),
    }


def _active_request(db: Db, request_id: uuid.UUID, lock: bool = False) -> VerificationRequest:
    query = select(VerificationRequest).where(VerificationRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    req = db.scalar(query)
    if req is None:
        raise HTTPException(404, "Verification request not found")
    return req


def require_trusted_merchant(req: VerificationRequest) -> None:
    """Rules of merchants that are not (or no longer) approved stop working."""
    profile = req.verifier.merchant_profile
    if profile is None or profile.status != "APPROVED":
        raise HTTPException(409, "This merchant is not currently approved")


def _require_trusted_issuer(issuer: Issuer) -> None:
    """Credentials from colleges that are not (or no longer) approved never verify."""
    if issuer.status != "APPROVED":
        raise HTTPException(409, "The issuing college is not currently approved")


@router.get("/requests/{request_id}")
def get_request(request_id: uuid.UUID, db: Db) -> dict[str, Any]:
    return {"request": request_public(_active_request(db, request_id))}


@router.post("/requests/{request_id}/challenge", status_code=201)
def create_challenge(request_id: uuid.UUID, db: Db) -> dict[str, Any]:
    req = _active_request(db, request_id)
    if not req.active:
        raise HTTPException(409, "This verification request is closed")
    require_trusted_merchant(req)
    _require_trusted_issuer(req.schema.issuer)
    now = utcnow()
    db.execute(delete(Challenge).where(Challenge.expires_at <= now))
    issued_time = int(time.time())
    lower, upper = resolve_bounds(
        req.schema.fields, req.predicates, datetime.fromtimestamp(issued_time, UTC).date()
    )
    challenge = Challenge(
        request_id=req.id,
        nonce=random_field_element(),
        issued_time=issued_time,
        lower=lower,
        upper=upper,
        expires_at=now + timedelta(seconds=get_settings().challenge_ttl_seconds),
    )
    db.add(challenge)
    issuer = req.schema.issuer
    return {
        "challenge": challenge.nonce,
        "current_time": str(issued_time),
        "lower": lower,
        "upper": upper,
        "scope": req.scope,
        "schema_hash": req.schema.schema_hash,
        "issuer": issuer_public(issuer),
        "root": issuer.tree_root,
        "expires_at": challenge.expires_at.isoformat(),
    }


@router.post("/requests/{request_id}/proofs", status_code=201)
def submit_proof(request_id: uuid.UUID, body: ProofIn, db: Db, zk: Zk) -> dict[str, Any]:
    try:
        check_shape(body)
    except ProofRejected as exc:
        raise HTTPException(exc.status, exc.message) from None

    # Locking the request serialises the single-use nullifier check.
    req = _active_request(db, request_id, lock=True)
    if not req.active:
        raise HTTPException(409, "This verification request is closed")
    require_trusted_merchant(req)

    # Consume the one-time challenge (deleted only if this request commits).
    challenge = db.execute(
        delete(Challenge)
        .where(
            Challenge.nonce == body.challenge,
            Challenge.request_id == req.id,
            Challenge.expires_at > utcnow(),
        )
        .returning(Challenge.issued_time, Challenge.lower, Challenge.upper)
    ).first()
    if challenge is None:
        raise HTTPException(400, "Challenge is unknown, expired or already used")

    try:
        nullifier = verify_presentation(
            db,
            zk,
            req=req,
            body=body,
            nonce=body.challenge,
            issued_time=challenge.issued_time,
            lower=challenge.lower,
            upper=challenge.upper,
        )
    except ProofRejected as exc:
        raise HTTPException(exc.status, exc.message) from None

    if req.single_use and db.scalar(
        select(Presentation.id)
        .where(Presentation.request_id == req.id, Presentation.nullifier == nullifier)
        .limit(1)
    ):
        raise HTTPException(409, "This credential has already been presented to this request")

    presentation = Presentation(
        request_id=req.id, nullifier=nullifier, receipt_code=new_receipt_code()
    )
    db.add(presentation)
    db.flush()
    return {
        "verified": True,
        "receipt_code": presentation.receipt_code,
        "verified_at": presentation.verified_at.isoformat(),
    }


@router.get("/receipts/{code}")
def check_receipt(db: Db, code: str) -> dict[str, Any]:
    if len(code) > 32:
        raise HTTPException(404, "Receipt not found")
    presentation = db.scalar(
        select(Presentation).where(Presentation.receipt_code == code.strip().upper())
    )
    if presentation is None:
        raise HTTPException(404, "Receipt not found")
    req = presentation.request
    return {
        "receipt_code": presentation.receipt_code,
        "verified_at": presentation.verified_at.isoformat(),
        "request": {
            "name": req.name,
            "verifier": business_name(req.verifier),
            "credential_type": req.schema.name,
            "issuer": req.schema.issuer.name,
            "conditions": request_public(req)["conditions"],
        },
    }

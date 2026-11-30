import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from ..checks import MIN_TTL_SECONDS, check_out, conclude, create_check, view_status
from ..config import get_settings
from ..deps import ApprovedMerchant, Db, MerchantUser, MyMerchant
from ..encoding import EncodingError, validate_predicates
from ..models import (
    CredentialSchema,
    Issuer,
    Presentation,
    VerificationCheck,
    VerificationRequest,
    utcnow,
)
from ..security import random_field_element
from ..serializers import presentation_out, request_public

router = APIRouter(prefix="/api/verifier", tags=["verifier"])


def _clean(value: str) -> str:
    return " ".join(value.split())


class RequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    schema_id: uuid.UUID
    predicates: list[dict[str, Any]] = Field(default_factory=list, max_length=4)
    single_use: bool = False

    _name = field_validator("name")(_clean)


class RequestPatch(BaseModel):
    active: bool


def _own_request(db: Db, user_id: uuid.UUID, request_id: uuid.UUID) -> VerificationRequest:
    req = db.scalar(
        select(VerificationRequest).where(
            VerificationRequest.id == request_id, VerificationRequest.verifier_id == user_id
        )
    )
    if req is None:
        raise HTTPException(404, "Verification request not found")
    return req


def _with_count(db: Db, req: VerificationRequest) -> dict[str, Any]:
    count = db.scalar(
        select(func.count()).select_from(Presentation).where(Presentation.request_id == req.id)
    )
    return {**request_public(req), "presentation_count": count}


@router.get("/requests")
def list_requests(user: MerchantUser, db: Db) -> dict[str, Any]:
    reqs = db.scalars(
        select(VerificationRequest)
        .where(VerificationRequest.verifier_id == user.id)
        .order_by(VerificationRequest.created_at.desc())
    ).all()
    return {"requests": [_with_count(db, r) for r in reqs]}


@router.post("/requests", status_code=201)
def create_request(
    body: RequestIn, user: MerchantUser, merchant: ApprovedMerchant, db: Db
) -> dict[str, Any]:
    schema = db.get(CredentialSchema, body.schema_id)
    if schema is None:
        raise HTTPException(404, "Credential type not found")
    issuer = db.get(Issuer, schema.issuer_id)
    if issuer is None or issuer.status != "APPROVED":
        raise HTTPException(409, "This credential type's college is not currently approved")
    try:
        predicates = validate_predicates(schema.fields, body.predicates)
    except EncodingError as exc:
        raise HTTPException(422, str(exc)) from exc
    req = VerificationRequest(
        verifier_id=user.id,
        schema_id=schema.id,
        name=body.name,
        description=body.description.strip(),
        predicates=predicates,
        scope=random_field_element(),
        single_use=body.single_use,
    )
    db.add(req)
    db.flush()
    db.refresh(req)
    return {"request": _with_count(db, req)}


@router.get("/requests/{request_id}")
def get_request(request_id: uuid.UUID, user: MerchantUser, db: Db) -> dict[str, Any]:
    req = _own_request(db, user.id, request_id)
    presentations = db.scalars(
        select(Presentation)
        .where(Presentation.request_id == req.id)
        .order_by(Presentation.verified_at.desc())
        .limit(200)
    ).all()
    return {
        "request": _with_count(db, req),
        "presentations": [presentation_out(p) for p in presentations],
    }


@router.patch("/requests/{request_id}")
def update_request(
    request_id: uuid.UUID, body: RequestPatch, user: MerchantUser, db: Db
) -> dict[str, Any]:
    req = _own_request(db, user.id, request_id)
    req.active = body.active
    return {"request": _with_count(db, req)}


@router.delete("/requests/{request_id}", status_code=204)
def delete_request(request_id: uuid.UUID, user: MerchantUser, db: Db) -> None:
    req = _own_request(db, user.id, request_id)
    # Open checks of a deleted rule can no longer be answered: close them explicitly.
    for check in db.scalars(
        select(VerificationCheck).where(
            VerificationCheck.request_id == req.id, VerificationCheck.status == "PENDING"
        )
    ):
        conclude(check, "CANCELLED", "rule_removed")
    db.delete(req)


# ---- verification checks: one per student interaction ---------------------------------

CHECK_VIEWS = ("PENDING", "ELIGIBLE", "NOT_ELIGIBLE", "CANCELLED", "EXPIRED")


class CheckIn(BaseModel):
    request_id: uuid.UUID
    # Merchant's own order or session id, echoed back in the result.
    reference: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")
    ttl_seconds: int | None = Field(default=None, ge=MIN_TTL_SECONDS, le=86400)


def _own_check(db: Db, merchant_id: uuid.UUID, check_id: uuid.UUID, lock: bool = False):
    query = select(VerificationCheck).where(
        VerificationCheck.id == check_id, VerificationCheck.merchant_id == merchant_id
    )
    if lock:
        query = query.with_for_update()
    check = db.scalar(query)
    if check is None:
        raise HTTPException(404, "Verification request not found")
    return check


@router.post("/checks", status_code=201)
def create_verification_check(body: CheckIn, merchant: ApprovedMerchant, db: Db) -> dict[str, Any]:
    rule = db.scalar(
        select(VerificationRequest).where(
            VerificationRequest.id == body.request_id,
            VerificationRequest.verifier_id == merchant.owner_id,
        )
    )
    if rule is None:
        raise HTTPException(404, "Verification rule not found")
    check = create_check(db, merchant, rule, ttl_seconds=body.ttl_seconds, reference=body.reference)
    return {
        "check": check_out(check),
        # The student opens this link; the nonce stays server-side.
        "verify_url": f"{get_settings().public_origin}/check/{check.id}",
    }


@router.get("/checks")
def list_checks(
    merchant: MyMerchant,
    db: Db,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    now = utcnow()
    query = select(VerificationCheck).where(VerificationCheck.merchant_id == merchant.id)
    if status is not None:
        if status not in CHECK_VIEWS:
            raise HTTPException(422, "Unknown status")
        if status == "EXPIRED":
            query = query.where(
                VerificationCheck.status == "PENDING", VerificationCheck.expires_at <= now
            )
        elif status == "PENDING":
            query = query.where(
                VerificationCheck.status == "PENDING", VerificationCheck.expires_at > now
            )
        else:
            query = query.where(VerificationCheck.status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(VerificationCheck.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {"checks": [check_out(c) for c in rows], "total": total}


@router.get("/checks/{check_id}")
def get_check(check_id: uuid.UUID, merchant: MyMerchant, db: Db) -> dict[str, Any]:
    """The authoritative result. A merchant's server reads this, never the browser."""
    return {"check": check_out(_own_check(db, merchant.id, check_id))}


@router.post("/checks/{check_id}/cancel")
def cancel_check(check_id: uuid.UUID, merchant: MyMerchant, db: Db) -> dict[str, Any]:
    # Cancelling only ever reduces risk, so it stays available to suspended merchants.
    check = _own_check(db, merchant.id, check_id, lock=True)
    if view_status(check) != "PENDING":
        raise HTTPException(409, "Only an open verification request can be cancelled")
    conclude(check, "CANCELLED")
    return {"check": check_out(check)}

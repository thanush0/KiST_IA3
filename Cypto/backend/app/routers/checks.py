"""The student's side of a verification check, and the simulated shop.

The check id is an unguessable capability (random UUID) held by the student's browser.
It authorises answering that one check and reading its (minimal) status, nothing else.
Results a merchant relies on come from the authenticated /api/verifier/checks API."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..checks import (
    MAX_ATTEMPTS,
    challenge_package,
    conclude,
    create_check,
    public_view,
    trust_problem,
    view_status,
)
from ..config import get_settings
from ..deps import Db, StudentUser, Zk
from ..models import (
    MerchantProfile,
    Presentation,
    VerificationCheck,
    VerificationRequest,
)
from ..presentations import ProofIn, ProofRejected, check_shape, verify_presentation
from ..security import new_receipt_code
from ..serializers import request_public

router = APIRouter(prefix="/api", tags=["checks"])


class DeclineIn(BaseModel):
    reason: Literal[
        "no_matching_credential",
        "credential_expired",
        "credential_revoked",
        "conditions_not_met",
        "declined",
    ] = "declined"


def _load(db: Db, check_id: uuid.UUID, lock: bool = False) -> VerificationCheck:
    query = select(VerificationCheck).where(VerificationCheck.id == check_id)
    if lock:
        query = query.with_for_update()
    check = db.scalar(query)
    if check is None:
        raise HTTPException(404, "Verification request not found")
    return check


def _require_open(check: VerificationCheck) -> None:
    status = view_status(check)
    if status != "PENDING":
        # One message for every closed state: replays learn nothing beyond "closed".
        raise HTTPException(409, "This verification request is no longer open")
    problem = trust_problem(check)
    if problem:
        raise HTTPException(409, problem)


@router.get("/checks/{check_id}")
def get_check(check_id: uuid.UUID, db: Db) -> dict[str, Any]:
    check = _load(db, check_id)
    out: dict[str, Any] = {"check": public_view(check), "challenge": None}
    if view_status(check) == "PENDING" and trust_problem(check) is None:
        out["challenge"] = challenge_package(check)
    return out


@router.post("/checks/{check_id}/proofs")
def submit_check_proof(check_id: uuid.UUID, body: ProofIn, db: Db, zk: Zk) -> dict[str, Any]:
    """Verifies the proof and settles the check. A rejected proof is a normal outcome
    (200, NOT_ELIGIBLE): it is recorded, so it has to be committed, not rolled back."""
    try:
        check_shape(body)
    except ProofRejected as exc:
        raise HTTPException(exc.status, exc.message) from None

    check = _load(db, check_id, lock=True)  # serialises replays of the same check
    _require_open(check)
    req = db.scalar(
        select(VerificationRequest)
        .where(VerificationRequest.id == check.request_id)
        .with_for_update()
    )
    assert req is not None  # trust_problem() rejects a check whose rule is gone

    try:
        if body.challenge != check.nonce:
            raise ProofRejected("mismatch", "Proof does not match this verification request")
        nullifier = verify_presentation(
            db,
            zk,
            req=req,
            body=body,
            nonce=check.nonce,
            issued_time=check.issued_time,
            lower=check.lower,
            upper=check.upper,
        )
        if req.single_use and db.scalar(
            select(Presentation.id)
            .where(Presentation.request_id == req.id, Presentation.nullifier == nullifier)
            .limit(1)
        ):
            raise ProofRejected("already_used", "Credential already used", 409)
    except ProofRejected as exc:
        check.attempts += 1
        retry = exc.code == "outdated_registry" and check.attempts < MAX_ATTEMPTS
        if not retry:
            conclude(check, "NOT_ELIGIBLE", exc.code)
        return {
            "result": "NOT_ELIGIBLE",
            "reason": exc.code,
            "retry": retry,
            "check": public_view(check),
        }

    presentation = Presentation(
        request_id=req.id, nullifier=nullifier, receipt_code=new_receipt_code()
    )
    db.add(presentation)
    check.attempts += 1
    conclude(check, "ELIGIBLE")
    db.flush()
    return {
        "result": "ELIGIBLE",
        "reason": None,
        "retry": False,
        "receipt_code": presentation.receipt_code,
        "check": public_view(check),
    }


@router.post("/checks/{check_id}/decline")
def decline_check(check_id: uuid.UUID, body: DeclineIn, db: Db) -> dict[str, Any]:
    """The wallet reports that it cannot or will not prove. This can only deny."""
    check = _load(db, check_id, lock=True)
    _require_open(check)
    conclude(check, "NOT_ELIGIBLE", body.reason)
    return {"check": public_view(check)}


# ---- simulated shop -------------------------------------------------------------------


def _shop_merchant(db: Db, merchant_id: uuid.UUID) -> MerchantProfile:
    """Only approved merchants have a shop page; everything else looks like 'no such shop'."""
    merchant = db.get(MerchantProfile, merchant_id)
    if not get_settings().demo_shop_enabled or merchant is None or merchant.status != "APPROVED":
        raise HTTPException(404, "Shop not found")
    return merchant


def _shop_rule(db: Db, merchant: MerchantProfile) -> VerificationRequest | None:
    if merchant.shop_rule_id is None:
        return None
    rule = db.get(VerificationRequest, merchant.shop_rule_id)
    if rule is None or not rule.active or rule.verifier_id != merchant.owner_id:
        return None
    if rule.schema.issuer.status != "APPROVED":
        return None
    return rule


@router.get("/shops/{merchant_id}")
def shop_info(merchant_id: uuid.UUID, db: Db) -> dict[str, Any]:
    merchant = _shop_merchant(db, merchant_id)
    rule = _shop_rule(db, merchant)
    claim = None
    if rule is not None:
        info = request_public(rule)
        claim = {
            "name": info["name"],
            "conditions": info["conditions"],
            "credential_type": info["schema"]["name"],
            "issuer": info["schema"]["issuer"]["name"],
        }
    return {
        "shop": {
            "merchant_id": str(merchant.id),
            "name": merchant.business_name,
            "description": merchant.description,
            "website": merchant.website,
            "category": merchant.category,
            "discount_percent": merchant.student_discount_percent,
            "discount_available": rule is not None,
            "claim": claim,
        }
    }


@router.post("/shops/{merchant_id}/checks", status_code=201)
def shop_start_check(merchant_id: uuid.UUID, student: StudentUser, db: Db) -> dict[str, Any]:
    """Stands in for the shop's own server calling POST /api/verifier/checks. The rule,
    expiry and everything cryptographic come from the merchant's configuration here: the
    browser supplies nothing but the shop it is looking at."""
    merchant = _shop_merchant(db, merchant_id)
    rule = _shop_rule(db, merchant)
    if rule is None:
        raise HTTPException(409, "This shop does not offer a student discount right now")
    check = create_check(db, merchant, rule, reference="demo-shop")
    return {"check_id": str(check.id), "expires_at": check.expires_at.isoformat()}

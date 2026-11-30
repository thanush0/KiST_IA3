"""Verification checks: one server-issued, expiring, nonce-bound eligibility request
per student interaction. See models.VerificationCheck.

What a merchant may learn from a check is limited to the fields built in `check_out`:
the outcome, a generic reason and timing. Never attributes, names or proof data."""

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import get_settings
from .encoding import resolve_bounds
from .models import MerchantProfile, VerificationCheck, VerificationRequest, utcnow
from .security import random_field_element
from .serializers import issuer_public, request_public

MAX_ATTEMPTS = 3
MIN_TTL_SECONDS = 60

# Reasons a student's wallet may report when it cannot build a proof. A report can only
# turn a pending check into NOT_ELIGIBLE, so trusting it can never grant anything.
STUDENT_REASONS = (
    "no_matching_credential",
    "credential_expired",
    "credential_revoked",
    "conditions_not_met",
    "declined",
)

REASON_LABELS = {
    "invalid_proof": "The proof could not be verified.",
    "mismatch": "The proof did not match this request.",
    "malformed": "The proof was malformed.",
    "outdated_registry": "The credential registry changed and the proof was out of date.",
    "issuer_unavailable": "The issuing college is not currently trusted.",
    "already_used": "This credential was already used for this offer.",
    "request_expired": "The request expired before a proof was received.",
    "request_cancelled": "The request was cancelled.",
    "no_matching_credential": "The student has no matching credential.",
    "credential_expired": "The student's credential has expired.",
    "credential_revoked": "The student's credential was revoked.",
    "conditions_not_met": "The student's credential does not meet the conditions.",
    "declined": "The student declined to share a proof.",
}


def view_status(check: VerificationCheck, now: datetime | None = None) -> str:
    """PENDING, ELIGIBLE, NOT_ELIGIBLE, CANCELLED, or EXPIRED (derived from the clock)."""
    if check.status == "PENDING" and check.expires_at <= (now or utcnow()):
        return "EXPIRED"
    return check.status


def eligibility(status: str) -> str | None:
    """The only verdicts a merchant acts on. Anything that is not ELIGIBLE is a no."""
    if status == "PENDING":
        return None
    return "ELIGIBLE" if status == "ELIGIBLE" else "NOT_ELIGIBLE"


def reason_of(check: VerificationCheck, status: str) -> str | None:
    if status == "EXPIRED":
        return "request_expired"
    if status == "CANCELLED":
        return "request_cancelled"
    return check.reason if status == "NOT_ELIGIBLE" else None


def _result(check: VerificationCheck) -> dict[str, Any]:
    status = view_status(check)
    reason = reason_of(check, status)
    return {
        "status": status,
        "eligibility": eligibility(status),
        "reason": reason,
        "reason_label": REASON_LABELS.get(reason or "") if reason else None,
    }


def check_out(check: VerificationCheck) -> dict[str, Any]:
    """Merchant view (history, polling). No nonce, no credential data."""
    return {
        "id": str(check.id),
        "rule": {
            "id": str(check.request_id) if check.request_id else None,
            "name": check.rule_name,
        },
        "reference": check.reference,
        **_result(check),
        "attempts": check.attempts,
        "created_at": check.created_at.isoformat(),
        "expires_at": check.expires_at.isoformat(),
        "completed_at": check.completed_at.isoformat() if check.completed_at else None,
    }


def trust_problem(check: VerificationCheck) -> str | None:
    """Why the claim can no longer be answered, or None if it can."""
    req = check.request
    if check.merchant.status != "APPROVED":
        return "This merchant is not currently approved"
    if req is None or not req.active:
        return "This verification request is closed"
    if req.schema.issuer.status != "APPROVED":
        return "The issuing college is not currently approved"
    return None


def challenge_package(check: VerificationCheck) -> dict[str, Any]:
    """Everything the wallet needs to build the proof. Same shape as a request challenge."""
    req = check.request
    assert req is not None
    issuer = req.schema.issuer
    return {
        "challenge": check.nonce,
        "current_time": str(check.issued_time),
        "lower": check.lower,
        "upper": check.upper,
        "scope": req.scope,
        "schema_hash": req.schema.schema_hash,
        "issuer": issuer_public(issuer),
        "root": issuer.tree_root,
        "expires_at": check.expires_at.isoformat(),
    }


def public_view(check: VerificationCheck) -> dict[str, Any]:
    """What the student's wallet (and the demo shop page) may see about a check."""
    merchant = check.merchant
    out: dict[str, Any] = {
        "id": str(check.id),
        "merchant": {"name": merchant.business_name, "website": merchant.website},
        "expires_at": check.expires_at.isoformat(),
        **_result(check),
        "rule": None,
    }
    req = check.request
    if req is not None:
        info = request_public(req)
        out["rule"] = {
            "name": info["name"],
            "description": info["description"],
            "conditions": info["conditions"],
            "single_use": info["single_use"],
            "schema": {"id": info["schema"]["id"], "name": info["schema"]["name"]},
            "issuer": info["schema"]["issuer"]["name"],
        }
    return out


def create_check(
    db: Session,
    merchant: MerchantProfile,
    rule: VerificationRequest,
    *,
    ttl_seconds: int | None = None,
    reference: str | None = None,
) -> VerificationCheck:
    """The nonce, time and bounds are all chosen here, never by a client."""
    settings = get_settings()
    if merchant.status != "APPROVED":
        raise HTTPException(403, "This merchant is not approved to create verification requests")
    if rule.verifier_id != merchant.owner_id:
        raise HTTPException(404, "Verification rule not found")
    if not rule.active:
        raise HTTPException(409, "This verification rule is disabled")
    if rule.schema.issuer.status != "APPROVED":
        raise HTTPException(409, "This credential type's college is not currently approved")

    now = utcnow()
    open_checks = db.scalar(
        select(func.count())
        .select_from(VerificationCheck)
        .where(
            VerificationCheck.merchant_id == merchant.id,
            VerificationCheck.status == "PENDING",
            VerificationCheck.expires_at > now,
        )
    )
    if (open_checks or 0) >= settings.max_open_checks_per_merchant:
        raise HTTPException(429, "Too many open verification requests - cancel or wait for some")

    ttl = min(
        max(ttl_seconds or settings.check_ttl_seconds, MIN_TTL_SECONDS),
        settings.check_max_ttl_seconds,
    )
    issued_time = int(time.time())
    lower, upper = resolve_bounds(
        rule.schema.fields, rule.predicates, datetime.fromtimestamp(issued_time, UTC).date()
    )
    check = VerificationCheck(
        id=uuid.uuid4(),
        merchant_id=merchant.id,
        request_id=rule.id,
        rule_name=rule.name,
        reference=reference,
        nonce=random_field_element(),
        issued_time=issued_time,
        lower=lower,
        upper=upper,
        expires_at=now + timedelta(seconds=ttl),
    )
    db.add(check)
    db.flush()
    return check


def conclude(check: VerificationCheck, status: str, reason: str | None = None) -> None:
    check.status = status
    check.reason = reason
    check.completed_at = utcnow()

"""Claim-invitation lifecycle: create, deliver, audit, validate.

The claim itself (which also signs the credential) lives in routers/wallet.py and
uses `load_for_claim` for every check, so the rules exist in exactly one place.
"""

import hmac
import logging
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import mailer
from .config import get_settings
from .models import ClaimEvent, Credential, CredentialClaimInvitation, User, utcnow
from .security import new_token, token_hash

log = logging.getLogger("proofpass.invitations")


def status_of(inv: CredentialClaimInvitation, now: datetime | None = None) -> str:
    if inv.used_at is not None:
        return "claimed"
    if inv.cancelled_at is not None:
        return "cancelled"
    if inv.expires_at <= (now or utcnow()):
        return "expired"
    return "pending"


def invitation_out(inv: CredentialClaimInvitation) -> dict[str, Any]:
    """What an issuer may see. Never the token or its hash."""
    return {
        "id": str(inv.id),
        "status": status_of(inv),
        "invited_email": inv.invited_email,
        "expires_at": inv.expires_at.isoformat(),
        "created_at": inv.created_at.isoformat(),
        "claimed_at": inv.used_at.isoformat() if inv.used_at else None,
        "cancelled_at": inv.cancelled_at.isoformat() if inv.cancelled_at else None,
        "delivery_status": inv.delivery_status,
    }


def record_event(
    db: Session,
    event_type: str,
    *,
    invitation: CredentialClaimInvitation | None = None,
    user: User | None = None,
    issuer_id: Any = None,
    detail: dict[str, Any] | None = None,
) -> None:
    db.add(
        ClaimEvent(
            invitation_id=invitation.id if invitation else None,
            credential_id=invitation.credential_id if invitation else None,
            issuer_id=invitation.issuer_id if invitation else issuer_id,
            user_id=user.id if user else None,
            event_type=event_type,
            detail=detail,
        )
    )


def create_invitation(
    db: Session, credential: Credential, invited_email: str
) -> tuple[CredentialClaimInvitation, str]:
    """Creates the invitation and returns it with the plaintext token (shown once)."""
    now = utcnow()
    # Any still-open invitation is replaced; a cancelled one can never become valid again.
    for old in db.scalars(
        select(CredentialClaimInvitation)
        .where(
            CredentialClaimInvitation.credential_id == credential.id,
            CredentialClaimInvitation.used_at.is_(None),
            CredentialClaimInvitation.cancelled_at.is_(None),
        )
        .with_for_update()
    ):
        old.cancelled_at = now
        record_event(db, "invitation_cancelled", invitation=old, detail={"reason": "replaced"})
    db.flush()

    token = new_token()  # 32 random bytes = 256 bits, URL-safe
    inv = CredentialClaimInvitation(
        credential_id=credential.id,
        issuer_id=credential.issuer_id,
        token_hash=token_hash(token),
        invited_email=invited_email,
        expires_at=now + timedelta(days=get_settings().invitation_ttl_days),
        created_at=now,
    )
    db.add(inv)
    db.flush()
    record_event(db, "invitation_created", invitation=inv)
    return inv, token


def claim_link(token: str) -> str:
    # In the URL fragment: browsers never send it to servers, so it stays out of
    # access logs and Referer headers.
    return f"{get_settings().public_origin}/claim#t={token}"


def deliver(inv: CredentialClaimInvitation, token: str, college_name: str) -> bool:
    """Call after the invitation is committed, so a sent link always resolves."""
    ok = mailer.send(
        mailer.invitation_message(
            to=inv.invited_email,
            college_name=college_name,
            link=claim_link(token),
            expires_at=inv.expires_at,
        )
    )
    inv.delivery_status = "sent" if ok else "failed"
    return ok


def cancel(db: Session, inv: CredentialClaimInvitation) -> None:
    if inv.used_at is not None:
        raise HTTPException(409, "This invitation has already been claimed")
    if inv.cancelled_at is not None:
        raise HTTPException(409, "This invitation is already cancelled")
    inv.cancelled_at = utcnow()
    record_event(db, "invitation_cancelled", invitation=inv, detail={"reason": "issuer"})


def _reject(
    db: Session,
    audit: bool,
    inv: CredentialClaimInvitation,
    user: User,
    event_type: str,
    status: int,
    message: str,
    reason: str | None = None,
) -> HTTPException:
    """Persists the audit event (the request's transaction would otherwise roll back
    with the error) and returns the exception for the caller to raise."""
    if audit:
        already = event_type == "invitation_expired" and db.scalar(
            select(ClaimEvent.id).where(
                ClaimEvent.invitation_id == inv.id, ClaimEvent.event_type == "invitation_expired"
            )
        )
        if not already:
            record_event(
                db,
                event_type,
                invitation=inv,
                user=user,
                detail={"reason": reason} if reason else None,
            )
        db.commit()
    return HTTPException(status, message)


def reject_claim(
    db: Session, inv: CredentialClaimInvitation, user: User, status: int, message: str, reason: str
) -> HTTPException:
    return _reject(db, True, inv, user, "claim_rejected", status, message, reason)


def load_for_claim(
    db: Session, user: User, token: str, *, claiming: bool
) -> tuple[CredentialClaimInvitation, Credential]:
    """Validates an invitation for the signed-in student and returns it with its credential.

    With claiming=True the rows are locked (invitation, then credential) and rejections
    are audited; preview (claiming=False) only reads.
    """
    digest = token_hash(token)
    query = select(CredentialClaimInvitation).where(CredentialClaimInvitation.token_hash == digest)
    if claiming:
        query = query.with_for_update()
    inv = db.scalar(query)
    if inv is None or not hmac.compare_digest(inv.token_hash, digest):
        raise HTTPException(404, "This invitation link is not valid")

    # Identity first: a different account learns nothing about the invitation's state.
    if user.email != inv.invited_email:
        raise _reject(
            db, claiming, inv, user, "wrong_student_attempt", 403,
            "This invitation was not issued to your account",
        )
    if inv.used_at is not None:
        raise _reject(
            db, claiming, inv, user, "reuse_attempt", 409,
            "This invitation has already been used",
        )
    if inv.cancelled_at is not None:
        raise _reject(
            db, claiming, inv, user, "claim_rejected", 410,
            "This invitation was cancelled by the college", "cancelled",
        )
    if inv.expires_at <= utcnow():
        raise _reject(
            db, claiming, inv, user, "invitation_expired", 410,
            "This invitation has expired - ask the college to send a new one",
        )
    if user.email_verified_at is None:
        raise _reject(
            db, claiming, inv, user, "claim_rejected", 403,
            "Verify your email address before claiming this credential", "email_unverified",
        )

    cred_query = select(Credential).where(Credential.id == inv.credential_id)
    if claiming:
        cred_query = cred_query.with_for_update()
    credential = db.scalar(cred_query)
    if (
        credential is None
        or credential.status != "offered"
        or credential.expiry <= int(time.time())
    ):
        raise _reject(
            db, claiming, inv, user, "claim_rejected", 410,
            "This credential is no longer available", "credential_unavailable",
        )
    return inv, credential

"""Platform administrator API: college review, approval and audit trail."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select

from ..deps import AdminUser, Db
from ..domains import email_domain
from ..models import (
    AdminActionLog,
    AuthSession,
    CollegeDocument,
    CollegeEmailDomain,
    Credential,
    Issuer,
    MerchantProfile,
    User,
    VerificationCheck,
    VerificationRequest,
    utcnow,
)
from ..serializers import user_out

router = APIRouter(prefix="/api/admin", tags=["admin"])

STATUSES = ("PENDING_VERIFICATION", "APPROVED", "REJECTED", "SUSPENDED")

# action -> (statuses it may be applied to, resulting status, reason required)
TRANSITIONS: dict[str, tuple[tuple[str, ...], str, bool]] = {
    "approve": (("PENDING_VERIFICATION",), "APPROVED", False),
    "reject": (("PENDING_VERIFICATION",), "REJECTED", True),
    "suspend": (("APPROVED",), "SUSPENDED", True),
    "reactivate": (("SUSPENDED",), "APPROVED", False),
}


class ReasonIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class SuspensionIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class StudentCollegeAssociationIn(BaseModel):
    issuer_id: uuid.UUID
    reason: str = Field(default="", max_length=500)


DOMAIN_STATUSES = ("PENDING", "APPROVED", "REJECTED")


def _issuer_counts(db: Db, issuer_id: uuid.UUID) -> dict[str, int]:
    counts = dict(
        db.execute(
            select(Credential.status, func.count())
            .where(Credential.issuer_id == issuer_id)
            .group_by(Credential.status)
        ).all()
    )
    return {
        "offered": counts.get("offered", 0),
        "active": counts.get("active", 0),
        "revoked": counts.get("revoked", 0),
    }


def _summary(db: Db, issuer: Issuer) -> dict[str, Any]:
    return {
        "id": str(issuer.id),
        "name": issuer.name,
        "email": issuer.email,
        "website": issuer.website,
        "college_type": issuer.college_type,
        "status": issuer.status,
        "status_reason": issuer.status_reason,
        "created_at": issuer.created_at.isoformat(),
        "reviewed_at": issuer.reviewed_at.isoformat() if issuer.reviewed_at else None,
        "credentials": _issuer_counts(db, issuer.id),
    }


def _log(db: Db, admin: User, action: str, issuer: Issuer, detail: dict[str, Any]) -> None:
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action=action,
            target_type="college",
            target_id=issuer.id,
            detail={"college": issuer.name, **detail},
        )
    )


def _log_out(entry: AdminActionLog) -> dict[str, Any]:
    return {
        "id": str(entry.id),
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": str(entry.target_id) if entry.target_id else None,
        "detail": entry.detail,
        "admin": entry.admin.name if entry.admin else None,
        "created_at": entry.created_at.isoformat(),
    }


def _domain_out(domain: CollegeEmailDomain) -> dict[str, Any]:
    return {
        "id": str(domain.id),
        "domain": domain.domain,
        "status": domain.status,
        "status_reason": domain.status_reason,
        "college": {"id": str(domain.issuer.id), "name": domain.issuer.name},
        "reviewed_at": domain.reviewed_at.isoformat() if domain.reviewed_at else None,
        "created_at": domain.created_at.isoformat(),
    }


@router.get("/college-domains")
def list_college_domains(
    admin: AdminUser,
    db: Db,
    status: str | None = Query(default=None, pattern="^[A-Z]{1,12}$"),
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    if status is not None and status not in DOMAIN_STATUSES:
        raise HTTPException(422, "Unknown status")
    query = select(CollegeEmailDomain)
    if status:
        query = query.where(CollegeEmailDomain.status == status)
    term = q.strip()
    if term:
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.join(Issuer, CollegeEmailDomain.issuer_id == Issuer.id).where(
            or_(
                CollegeEmailDomain.domain.ilike(like, escape="\\"),
                Issuer.name.ilike(like, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    domains = db.scalars(
        query.order_by(CollegeEmailDomain.created_at.desc(), CollegeEmailDomain.id.desc()).limit(limit).offset(offset)
    ).all()
    return {"domains": [_domain_out(domain) for domain in domains], "total": total}


def _review_domain(
    domain_id: uuid.UUID, action: str, body: ReasonIn, admin: User, db: Db
) -> dict[str, Any]:
    domain = db.scalar(
        select(CollegeEmailDomain)
        .where(CollegeEmailDomain.id == domain_id)
        .with_for_update()
    )
    if domain is None:
        raise HTTPException(404, "College domain not found")
    if domain.status != "PENDING":
        raise HTTPException(409, f"Cannot {action} a domain whose status is {domain.status}")
    reason = " ".join(body.reason.split())
    if action == "reject" and not reason:
        raise HTTPException(422, "A reason is required")
    domain.status = "APPROVED" if action == "approve" else "REJECTED"
    domain.status_reason = reason or None
    domain.reviewed_by = admin.id
    domain.reviewed_at = utcnow()
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action=f"college_domain.{action}",
            target_type="college_domain",
            target_id=domain.id,
            detail={"domain": domain.domain, "college": domain.issuer.name, "reason": reason},
        )
    )
    return {"domain": _domain_out(domain)}


@router.post("/college-domains/{domain_id}/approve")
def approve_college_domain(
    domain_id: uuid.UUID, admin: AdminUser, db: Db, body: ReasonIn | None = None
) -> dict[str, Any]:
    return _review_domain(domain_id, "approve", body or ReasonIn(), admin, db)


@router.post("/college-domains/{domain_id}/reject")
def reject_college_domain(
    domain_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db
) -> dict[str, Any]:
    return _review_domain(domain_id, "reject", body, admin, db)


@router.get("/stats")
def stats(admin: AdminUser, db: Db) -> dict[str, Any]:
    def count(query: Any) -> int:
        return db.scalar(query) or 0

    by_status = dict(db.execute(select(Issuer.status, func.count()).group_by(Issuer.status)).all())
    return {
        "colleges": {
            "total": sum(by_status.values()),
            "pending": by_status.get("PENDING_VERIFICATION", 0),
            "approved": by_status.get("APPROVED", 0),
            "rejected": by_status.get("REJECTED", 0),
            "suspended": by_status.get("SUSPENDED", 0),
        },
        "credentials_issued": count(
            select(func.count()).select_from(Credential).where(Credential.status != "offered")
        ),
        "students": count(select(func.count()).select_from(User).where(User.role == "student")),
        "merchants": count(select(func.count()).select_from(User).where(User.role == "merchant")),
        "merchants_pending": count(
            select(func.count())
            .select_from(MerchantProfile)
            .where(MerchantProfile.status == "PENDING_VERIFICATION")
        ),
        "verification_requests": count(select(func.count()).select_from(VerificationRequest)),
    }


@router.get("/colleges")
def list_colleges(
    admin: AdminUser,
    db: Db,
    status: str | None = Query(default=None, pattern="^[A-Z_]{1,30}$"),
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    if status is not None and status not in STATUSES:
        raise HTTPException(422, "Unknown status")
    query = select(Issuer)
    if status:
        query = query.where(Issuer.status == status)
    term = q.strip()
    if term:
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(Issuer.name.ilike(like, escape="\\"), Issuer.email.ilike(like, escape="\\"))
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(Issuer.created_at.desc(), Issuer.id.desc()).limit(limit).offset(offset)).all()
    return {"colleges": [_summary(db, i) for i in rows], "total": total}


def _get_college(db: Db, college_id: uuid.UUID, lock: bool = False) -> Issuer:
    query = select(Issuer).where(Issuer.id == college_id)
    if lock:
        query = query.with_for_update()
    issuer = db.scalar(query)
    if issuer is None:
        raise HTTPException(404, "College not found")
    return issuer


@router.get("/colleges/{college_id}")
def college_detail(college_id: uuid.UUID, admin: AdminUser, db: Db) -> dict[str, Any]:
    issuer = _get_college(db, college_id)
    documents = db.execute(
        select(
            CollegeDocument.id,
            CollegeDocument.filename,
            CollegeDocument.content_type,
            CollegeDocument.size,
            CollegeDocument.sha256,
            CollegeDocument.created_at,
        )
        .where(CollegeDocument.issuer_id == issuer.id)
        .order_by(CollegeDocument.created_at)
    ).all()
    owner = db.get(User, issuer.owner_id)
    return {
        "college": {
            **_summary(db, issuer),
            "description": issuer.description,
            "address": issuer.address,
            "affiliation": issuer.affiliation,
            "accreditation": issuer.accreditation,
            "admin_name": issuer.admin_name,
            "admin_designation": issuer.admin_designation,
            "contact_number": issuer.contact_number,
            "account_email": owner.email if owner else None,
            "pubkey": {"ax": issuer.pubkey_ax, "ay": issuer.pubkey_ay},
        },
        "documents": [
            {
                "id": str(d.id),
                "filename": d.filename,
                "content_type": d.content_type,
                "size": d.size,
                "sha256": d.sha256,
                "uploaded_at": d.created_at.isoformat(),
            }
            for d in documents
        ],
    }


@router.get("/colleges/{college_id}/documents/{document_id}")
def download_document(
    college_id: uuid.UUID, document_id: uuid.UUID, admin: AdminUser, db: Db
) -> Response:
    doc = db.scalar(
        select(CollegeDocument).where(
            CollegeDocument.id == document_id, CollegeDocument.issuer_id == college_id
        )
    )
    if doc is None:
        raise HTTPException(404, "Document not found")
    # Always a download, never rendered inline in our origin.
    return Response(
        content=doc.data,
        media_type=doc.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.filename}"',
            "Content-Security-Policy": "default-src \'none\'; sandbox",
        },
    )


@router.get("/colleges/{college_id}/activity")
def college_activity(college_id: uuid.UUID, admin: AdminUser, db: Db) -> dict[str, Any]:
    issuer = _get_college(db, college_id)
    recent = db.scalars(
        select(Credential)
        .where(Credential.issuer_id == issuer.id)
        .order_by(Credential.created_at.desc())
        .limit(25)
    ).all()
    history = db.scalars(
        select(AdminActionLog)
        .where(AdminActionLog.target_id == issuer.id)
        .order_by(AdminActionLog.created_at.desc(), AdminActionLog.id.desc())
        .limit(50)
    ).all()
    return {
        "credentials": _issuer_counts(db, issuer.id),
        "recent": [
            {
                "id": str(c.id),
                "credential_type": c.schema.name,
                "status": c.status,
                "created_at": c.created_at.isoformat(),
                "claimed_at": c.claimed_at.isoformat() if c.claimed_at else None,
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
            }
            for c in recent
        ],
        "history": [_log_out(h) for h in history],
    }


def _apply(
    action: str, college_id: uuid.UUID, body: ReasonIn, admin: User, db: Db
) -> dict[str, Any]:
    allowed_from, new_status, reason_required = TRANSITIONS[action]
    reason = " ".join(body.reason.split())
    if reason_required and not reason:
        raise HTTPException(422, "A reason is required")
    issuer = _get_college(db, college_id, lock=True)
    if issuer.status not in allowed_from:
        raise HTTPException(409, f"Cannot {action} a college whose status is {issuer.status}")
    previous = issuer.status
    issuer.status = new_status
    issuer.status_reason = reason or None
    issuer.reviewed_by = admin.id
    issuer.reviewed_at = utcnow()
    _log(
        db,
        admin,
        f"college.{action}",
        issuer,
        {"from": previous, "to": new_status, "reason": reason},
    )
    return {"college": _summary(db, issuer)}


@router.post("/colleges/{college_id}/approve")
def approve(college_id: uuid.UUID, admin: AdminUser, db: Db, body: ReasonIn | None = None):
    return _apply("approve", college_id, body or ReasonIn(), admin, db)


@router.post("/colleges/{college_id}/reject")
def reject(college_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db):
    return _apply("reject", college_id, body, admin, db)


@router.post("/colleges/{college_id}/suspend")
def suspend(college_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db):
    return _apply("suspend", college_id, body, admin, db)


@router.post("/colleges/{college_id}/reactivate")
def reactivate(college_id: uuid.UUID, admin: AdminUser, db: Db, body: ReasonIn | None = None):
    return _apply("reactivate", college_id, body or ReasonIn(), admin, db)


# ---- merchants: same review workflow as colleges --------------------------------------

def _merchant_summary(db: Db, profile: MerchantProfile) -> dict[str, Any]:
    def count(query: Any) -> int:
        return db.scalar(query) or 0

    return {
        "id": str(profile.id),
        "business_name": profile.business_name,
        "description": profile.description,
        "email": profile.email,
        "website": profile.website,
        "category": profile.category,
        "owner": {"name": profile.owner.name, "email": profile.owner.email},
        "status": profile.status,
        "status_reason": profile.status_reason,
        "created_at": profile.created_at.isoformat(),
        "reviewed_at": profile.reviewed_at.isoformat() if profile.reviewed_at else None,
        "rules": count(
            select(func.count())
            .select_from(VerificationRequest)
            .where(VerificationRequest.verifier_id == profile.owner_id)
        ),
        # Counts only: administrators never see which students were checked.
        "checks": count(
            select(func.count())
            .select_from(VerificationCheck)
            .where(VerificationCheck.merchant_id == profile.id)
        ),
    }


@router.get("/merchants")
def list_merchants(
    admin: AdminUser,
    db: Db,
    status: str | None = Query(default=None, pattern="^[A-Z_]{1,30}$"),
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    if status is not None and status not in STATUSES:
        raise HTTPException(422, "Unknown status")
    query = select(MerchantProfile)
    if status:
        query = query.where(MerchantProfile.status == status)
    term = q.strip()
    if term:
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(
                MerchantProfile.business_name.ilike(like, escape="\\"),
                MerchantProfile.email.ilike(like, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(MerchantProfile.created_at.desc(), MerchantProfile.id.desc()).limit(limit).offset(offset)).all()
    return {"merchants": [_merchant_summary(db, m) for m in rows], "total": total}


def _apply_merchant(
    action: str, merchant_id: uuid.UUID, body: ReasonIn, admin: User, db: Db
) -> dict[str, Any]:
    allowed_from, new_status, reason_required = TRANSITIONS[action]
    reason = " ".join(body.reason.split())
    if reason_required and not reason:
        raise HTTPException(422, "A reason is required")
    profile = db.scalar(
        select(MerchantProfile).where(MerchantProfile.id == merchant_id).with_for_update()
    )
    if profile is None:
        raise HTTPException(404, "Merchant not found")
    if profile.status not in allowed_from:
        raise HTTPException(409, f"Cannot {action} a merchant whose status is {profile.status}")
    previous = profile.status
    profile.status = new_status
    profile.status_reason = reason or None
    profile.reviewed_by = admin.id
    profile.reviewed_at = utcnow()
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action=f"merchant.{action}",
            target_type="merchant",
            target_id=profile.id,
            detail={
                "merchant": profile.business_name,
                "from": previous,
                "to": new_status,
                "reason": reason,
            },
        )
    )
    return {"merchant": _merchant_summary(db, profile)}


@router.post("/merchants/{merchant_id}/approve")
def approve_merchant(
    merchant_id: uuid.UUID, admin: AdminUser, db: Db, body: ReasonIn | None = None
):
    return _apply_merchant("approve", merchant_id, body or ReasonIn(), admin, db)


@router.post("/merchants/{merchant_id}/reject")
def reject_merchant(merchant_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db):
    return _apply_merchant("reject", merchant_id, body, admin, db)


@router.post("/merchants/{merchant_id}/suspend")
def suspend_merchant(merchant_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db):
    return _apply_merchant("suspend", merchant_id, body, admin, db)


@router.post("/merchants/{merchant_id}/reactivate")
def reactivate_merchant(
    merchant_id: uuid.UUID, admin: AdminUser, db: Db, body: ReasonIn | None = None
):
    return _apply_merchant("reactivate", merchant_id, body or ReasonIn(), admin, db)


@router.get("/audit-log")
def audit_log(
    admin: AdminUser,
    db: Db,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    rows = db.scalars(
        select(AdminActionLog)
        .order_by(AdminActionLog.created_at.desc(), AdminActionLog.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count()).select_from(AdminActionLog)) or 0
    return {"entries": [_log_out(r) for r in rows], "total": total}


@router.get("/users")
def list_users(
    admin: AdminUser,
    db: Db,
    q: str = Query(default="", max_length=100),
    suspended: bool | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=100000),
) -> dict[str, Any]:
    query = select(User)
    if suspended is True:
        query = query.where(User.suspended_at.is_not(None))
    elif suspended is False:
        query = query.where(User.suspended_at.is_(None))
    term = q.strip()
    if term:
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.where(
            or_(User.email.ilike(like, escape="\\"), User.name.ilike(like, escape="\\"))
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)).all()
    return {
        "total": total,
        "users": [
            {
                **user_out(user),
                "suspended_at": user.suspended_at.isoformat() if user.suspended_at else None,
                "suspended_reason": user.suspended_reason,
            }
            for user in rows
        ]
    }


@router.post("/users/{user_id}/college-association")
def associate_student_with_college(
    user_id: uuid.UUID, body: StudentCollegeAssociationIn, admin: AdminUser, db: Db
) -> dict[str, Any]:
    """Repair an unlinked legacy student only when their exact domain belongs to the college."""
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(404, "User not found")
    if user.role != "student":
        raise HTTPException(409, "Only student accounts can be linked to a college")
    if user.issuer_id is not None:
        raise HTTPException(409, "This student is already linked to a college")
    try:
        domain_name = email_domain(user.email)
    except ValueError:
        raise HTTPException(409, "The student's email address has no valid college domain") from None

    domain = db.scalar(
        select(CollegeEmailDomain)
        .where(
            CollegeEmailDomain.domain == domain_name,
            CollegeEmailDomain.issuer_id == body.issuer_id,
            CollegeEmailDomain.status == "APPROVED",
        )
        .with_for_update()
    )
    if domain is None:
        raise HTTPException(409, "The selected college does not own this approved email domain")
    issuer = db.scalar(select(Issuer).where(Issuer.id == body.issuer_id).with_for_update())
    if issuer is None or issuer.status != "APPROVED":
        raise HTTPException(409, "The selected college is not approved")

    reason = " ".join(body.reason.split())
    user.issuer_id = issuer.id
    user.college = issuer
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action="user.college_associated",
            target_type="user",
            target_id=user.id,
            detail={
                "student_email": user.email,
                "college": issuer.name,
                "domain": domain.domain,
                "reason": reason,
            },
        )
    )
    return {"user": user_out(user)}


@router.post("/users/{user_id}/suspend", status_code=204)
def suspend_user(user_id: uuid.UUID, body: SuspensionIn, admin: AdminUser, db: Db) -> None:
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(404, "User not found")
    if user.role == "admin":
        raise HTTPException(400, "Administrator accounts cannot be suspended here")
    if user.suspended_at is not None:
        raise HTTPException(409, "User already suspended")
    reason = " ".join(body.reason.split())
    if not reason:
        raise HTTPException(422, "A reason is required")
    user.suspended_at = utcnow()
    user.suspended_reason = reason
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action="user.suspend",
            target_type="user",
            target_id=user.id,
            detail={"email": user.email, "reason": reason},
        )
    )


@router.post("/users/{user_id}/reactivate", status_code=204)
def reactivate_user(user_id: uuid.UUID, body: ReasonIn, admin: AdminUser, db: Db) -> None:
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(404, "User not found")
    if user.suspended_at is None:
        raise HTTPException(409, "User is not suspended")
    reason = " ".join(body.reason.split())
    user.suspended_at = None
    user.suspended_reason = None
    db.add(
        AdminActionLog(
            admin_id=admin.id,
            action="user.reactivate",
            target_type="user",
            target_id=user.id,
            detail={"email": user.email, "reason": reason},
        )
    )


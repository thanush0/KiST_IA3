from datetime import timedelta
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from .. import mailer
from ..config import get_settings
from ..deps import (
    CurrentSession,
    CurrentUser,
    Db,
    clear_session_cookie,
    set_session_cookie,
)
from ..models import AuthSession, CollegeEmailDomain, EmailVerification, Issuer, User, utcnow
from ..domains import email_domain
from ..security import clean_email as _clean_email
from ..security import hash_password, new_token, token_hash, verify_password
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _clean_name(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Name is required")
    return value


def _clean_student_email(value: str) -> str:
    normalized = _clean_email(value)
    local_part = normalized.rsplit("@", 1)[0]
    return f"{local_part}@{email_domain(normalized)}"


class Vault(BaseModel):
    """Holder secret, encrypted client-side. Opaque to the server."""

    salt: str = Field(pattern=r"^[A-Za-z0-9+/=]{16,64}$")
    iv: str = Field(pattern=r"^[A-Za-z0-9+/=]{16,32}$")
    ciphertext: str = Field(pattern=r"^[A-Za-z0-9+/=]{16,512}$")


class RegisterIn(BaseModel):
    email: str
    name: str = Field(max_length=100)
    password: str = Field(min_length=10, max_length=128)
    # Self-service student accounts only. Colleges register through /api/colleges/register
    # and merchants through /api/merchants/register (both reviewed by an administrator);
    # administrators are provisioned on the server.
    role: Literal["student"] = "student"

    _email = field_validator("email")(_clean_student_email)
    _name = field_validator("name")(_clean_name)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ResendVerificationIn(BaseModel):
    email: str

    _email = field_validator("email")(_clean_student_email)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class ProfileIn(BaseModel):
    name: str = Field(max_length=100)

    _name = field_validator("name")(_clean_name)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    # Re-encrypted vault; required when the account has a wallet identity.
    vault: Vault | None = None


def start_session(db: Db, response: Response, user: User) -> dict[str, Any]:
    db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.expires_at <= utcnow()
        )
    )
    token, csrf = new_token(), new_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=token_hash(token),
            csrf_token=csrf,
            expires_at=utcnow() + timedelta(hours=get_settings().session_ttl_hours),
        )
    )
    set_session_cookie(response, token)
    return {"user": user_out(user), "csrf_token": csrf}


RESEND_COOLDOWN_SECONDS = 60


def issue_verification(db: Db, user: User) -> str:
    """Replaces any outstanding link with a fresh one; returns the plaintext token."""
    db.execute(
        delete(EmailVerification).where(
            EmailVerification.user_id == user.id, EmailVerification.used_at.is_(None)
        )
    )
    token = new_token()
    db.add(
        EmailVerification(
            user_id=user.id,
            token_hash=token_hash(token),
            expires_at=utcnow() + timedelta(hours=get_settings().email_verification_ttl_hours),
        )
    )
    db.flush()
    return token


def send_verification(user: User, token: str, expires_at: Any) -> bool:
    link = f"{get_settings().public_origin}/verify-email#t={token}"
    return mailer.send(
        mailer.verification_message(to=user.email, name=user.name, link=link, expires_at=expires_at)
    )


def _issue_and_send(db: Db, user: User) -> bool:
    token = issue_verification(db, user)
    expires = utcnow() + timedelta(hours=get_settings().email_verification_ttl_hours)
    db.commit()  # a link must never be mailed before it exists in the database
    return send_verification(user, token, expires)


@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Db) -> dict[str, Any]:
    """Create an unverified student account only for an approved college domain.

    Registration deliberately does not create a session. A student must prove control
    of the college mailbox and then sign in manually.
    """
    try:
        domain_name = email_domain(body.email)
    except ValueError as exc:
        raise HTTPException(422, "Enter a valid college email address") from exc

    domain = db.scalar(
        select(CollegeEmailDomain)
        .where(CollegeEmailDomain.domain == domain_name)
        .with_for_update()
    )
    if domain is None:
        raise HTTPException(403, "Registration is limited to approved college email domains")
    if domain.status == "PENDING":
        raise HTTPException(403, "This college email domain is awaiting administrator approval")
    if domain.status == "REJECTED":
        raise HTTPException(403, "This college email domain was rejected and cannot be used")
    if domain.status != "APPROVED":
        raise HTTPException(403, "This college email domain is not approved")

    issuer = db.scalar(
        select(Issuer).where(Issuer.id == domain.issuer_id).with_for_update()
    )
    if issuer is None or issuer.status != "APPROVED":
        raise HTTPException(403, "The associated college is not approved for student registration")

    user = User(
        email=body.email,
        name=body.name,
        role=body.role,
        issuer_id=issuer.id,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None

    sent = _issue_and_send(db, user)
    return {"registered": True, "verification_sent": sent}


@router.post("/verify-email")
def verify_email(body: VerifyEmailIn, db: Db) -> dict[str, Any]:
    # Resend locks User before replacing EmailVerification rows. Use the same lock
    # order here so concurrent verify/resend requests cannot deadlock.
    candidate = db.scalar(
        select(EmailVerification).where(
            EmailVerification.token_hash == token_hash(body.token)
        )
    )
    if candidate is None:
        raise HTTPException(400, "This verification link is invalid or has expired")

    user = db.scalar(select(User).where(User.id == candidate.user_id).with_for_update())
    if user is None:
        raise HTTPException(400, "This verification link is invalid or has expired")

    record = db.scalar(
        select(EmailVerification)
        .where(EmailVerification.id == candidate.id, EmailVerification.user_id == user.id)
        .with_for_update()
    )
    if record is None or record.used_at is not None or record.expires_at <= utcnow():
        raise HTTPException(400, "This verification link is invalid or has expired")

    record.used_at = utcnow()
    if user.email_verified_at is None:
        user.email_verified_at = record.used_at
    return {"verified": True}


@router.post("/resend-verification")
def resend_verification(body: ResendVerificationIn, db: Db) -> dict[str, Any]:
    """Public, enumeration-resistant resend endpoint for users who cannot sign in yet."""
    user = db.scalar(
        select(User)
        .where(User.email == body.email, User.role == "student")
        .with_for_update()
    )
    if user is not None and user.email_verified_at is None:
        latest = db.scalar(
            select(EmailVerification.created_at)
            .where(EmailVerification.user_id == user.id)
            .order_by(EmailVerification.created_at.desc())
            .limit(1)
        )
        cooldown_elapsed = (
            latest is None
            or (utcnow() - latest).total_seconds() >= RESEND_COOLDOWN_SECONDS
        )
        if cooldown_elapsed:
            _issue_and_send(db, user)

    # Do not reveal whether an address belongs to an account or whether it is verified.
    return {
        "message": "If a pending ProofPass student account exists for this address, "
        "a verification email will be sent when the resend cooldown allows it."
    }


@router.post("/login")
def login(body: LoginIn, db: Db, response: Response) -> dict[str, Any]:
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        raise HTTPException(401, "Incorrect email or password")
    if user.suspended_at is not None:
        raise HTTPException(403, "This account has been suspended")
    if user.role == "student" and user.issuer_id is None:
        raise HTTPException(403, "Your student account is not linked to an approved college")
    if user.role == "student" and user.email_verified_at is None:
        raise HTTPException(403, "Verify your college email address before signing in")
    return start_session(db, response, user)


@router.post("/logout", status_code=204)
def logout(session: CurrentSession, db: Db, response: Response) -> None:
    db.delete(session)
    clear_session_cookie(response)


@router.get("/me")
def me(session: CurrentSession) -> dict[str, Any]:
    return {"user": user_out(session.user), "csrf_token": session.csrf_token}


@router.patch("/profile")
def update_profile(body: ProfileIn, user: CurrentUser) -> dict[str, Any]:
    user.name = body.name
    return {"user": user_out(user)}


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, session: CurrentSession, db: Db) -> None:
    user = session.user
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if user.vault is not None:
        if body.vault is None:
            raise HTTPException(400, "The wallet vault must be re-encrypted with the new password")
        user.vault = body.vault.model_dump()
    user.password_hash = hash_password(body.new_password)
    # Sign out every other device.
    db.execute(
        delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.id != session.id)
    )

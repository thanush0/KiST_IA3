import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuthSession, Issuer, MerchantProfile, User, utcnow
from .security import token_hash
from .zk import ZKWorker, get_zk

SESSION_COOKIE = "pp_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

Db = Annotated[Session, Depends(get_db)]
Zk = Annotated[ZKWorker, Depends(get_zk)]


def client_ip(request: Request) -> str:
    if get_settings().trust_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def set_session_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=bool(settings.cookie_secure),
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def get_auth_session(request: Request, db: Db) -> AuthSession:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Not signed in")
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == token_hash(token), AuthSession.expires_at > utcnow()
        )
    )
    if session is None:
        raise HTTPException(401, "Session expired - please sign in again")
    if session.user.suspended_at is not None:
        # Defense in depth: suspended accounts cannot keep using previously issued cookies.
        raise HTTPException(403, "This account has been suspended")
    if session.user.role == "student" and session.user.issuer_id is None:
        raise HTTPException(403, "Your student account is not linked to an approved college")
    if session.user.role == "student" and session.user.email_verified_at is None:
        # Legacy sessions created before email verification was mandatory must not bypass it.
        raise HTTPException(403, "Verify your college email address before using this account")
    if request.method not in SAFE_METHODS:
        sent = request.headers.get("x-csrf-token", "")
        if not hmac.compare_digest(sent, session.csrf_token):
            raise HTTPException(403, "Invalid CSRF token")
    return session


CurrentSession = Annotated[AuthSession, Depends(get_auth_session)]


def get_current_user(session: CurrentSession) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*roles: str):  # type: ignore[no-untyped-def]
    """Dependency that only lets accounts with one of `roles` through."""

    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your account type cannot use this feature")
        return user

    return check


StudentUser = Annotated[User, Depends(require_role("student"))]
CollegeUser = Annotated[User, Depends(require_role("college"))]
MerchantUser = Annotated[User, Depends(require_role("merchant"))]
AdminUser = Annotated[User, Depends(require_role("admin"))]

NOT_APPROVED_MESSAGES = {
    "PENDING_VERIFICATION": "Your college application is awaiting administrator approval",
    "REJECTED": "Your college application was rejected",
    "SUSPENDED": "Your college has been suspended by the platform administrator",
}


def get_my_issuer(user: CollegeUser, db: Db) -> Issuer:
    issuer = db.scalar(select(Issuer).where(Issuer.owner_id == user.id))
    if issuer is None:
        raise HTTPException(404, "College profile not found")
    return issuer


MyIssuer = Annotated[Issuer, Depends(get_my_issuer)]


def get_approved_issuer(issuer: MyIssuer) -> Issuer:
    """Gate for everything that creates trusted credentials."""
    if issuer.status != "APPROVED":
        raise HTTPException(403, NOT_APPROVED_MESSAGES.get(issuer.status, "Not approved"))
    return issuer


ApprovedIssuer = Annotated[Issuer, Depends(get_approved_issuer)]


MERCHANT_NOT_APPROVED_MESSAGES = {
    "PENDING_VERIFICATION": "Your business is awaiting administrator approval",
    "REJECTED": "Your business application was rejected",
    "SUSPENDED": "Your business has been suspended by the platform administrator",
}


def get_my_merchant(user: MerchantUser, db: Db) -> MerchantProfile:
    profile = db.scalar(select(MerchantProfile).where(MerchantProfile.owner_id == user.id))
    if profile is None:
        raise HTTPException(404, "Merchant profile not found")
    return profile


MyMerchant = Annotated[MerchantProfile, Depends(get_my_merchant)]


def get_approved_merchant(profile: MyMerchant) -> MerchantProfile:
    """Gate for everything that asks students to prove something."""
    if profile.status != "APPROVED":
        raise HTTPException(403, MERCHANT_NOT_APPROVED_MESSAGES.get(profile.status, "Not approved"))
    return profile


ApprovedMerchant = Annotated[MerchantProfile, Depends(get_approved_merchant)]

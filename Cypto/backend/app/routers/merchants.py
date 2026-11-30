"""Merchant registration and business profile. A new merchant is PENDING_VERIFICATION
and cannot create verification requests until a platform administrator approves it."""

import re
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import Db, MyMerchant
from ..models import MERCHANT_CATEGORIES, MerchantProfile, User, VerificationRequest
from ..security import hash_password
from ..serializers import merchant_out
from .auth import _clean_email, _clean_name, start_session

router = APIRouter(prefix="/api/merchants", tags=["merchants"])

Category = Literal[
    "Retail", "Food & drink", "Software", "Education", "Travel", "Entertainment", "Other"
]


def _clean(value: str) -> str:
    return " ".join(value.split())


def _website(value: str) -> str:
    value = value.strip()
    if not re.match(r"^https?://[^\s/]+\.[^\s/]+(/\S*)?$", value, re.IGNORECASE):
        raise ValueError("Enter the business website, starting with http:// or https://")
    return value


class MerchantRegistration(BaseModel):
    business_name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    website: str = Field(max_length=200)
    category: Category
    # The owner's own account: signs in with `email`. The business email defaults to it.
    owner_name: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=254)
    business_email: str | None = Field(default=None, max_length=254)
    password: str = Field(min_length=10, max_length=128)

    _text = field_validator("business_name", "description")(_clean)
    _owner = field_validator("owner_name")(_clean_name)
    _email = field_validator("email")(_clean_email)
    _website_ok = field_validator("website")(_website)

    @field_validator("business_email")
    @classmethod
    def _business_email(cls, value: str | None) -> str | None:
        return _clean_email(value) if value else None


class ProfilePatch(BaseModel):
    """Only fields that do not change who the business is. The name and sign-in email
    were reviewed by the administrator and stay fixed."""

    description: str | None = Field(default=None, max_length=500)
    website: str | None = Field(default=None, max_length=200)
    category: Category | None = None
    student_discount_percent: int | None = Field(default=None, ge=1, le=90)
    shop_rule_id: uuid.UUID | None = None

    @field_validator("description")
    @classmethod
    def _description(cls, value: str | None) -> str | None:
        return _clean(value) if value is not None else None

    @field_validator("website")
    @classmethod
    def _site(cls, value: str | None) -> str | None:
        return _website(value) if value is not None else None


@router.get("/categories")
def categories() -> dict[str, Any]:
    return {"categories": list(MERCHANT_CATEGORIES)}


@router.post("/register", status_code=201)
def register_merchant(body: MerchantRegistration, db: Db, response: Response) -> dict[str, Any]:
    user = User(
        email=body.email,
        name=body.owner_name,
        role="merchant",
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None
    profile = MerchantProfile(
        owner_id=user.id,
        business_name=body.business_name,
        description=body.description,
        email=body.business_email or body.email,
        website=body.website,
        category=body.category,
        status="PENDING_VERIFICATION",
    )
    db.add(profile)
    db.flush()
    session = start_session(db, response, user)
    return {**session, "status": profile.status}


@router.get("/me")
def my_profile(profile: MyMerchant) -> dict[str, Any]:
    return {"merchant": merchant_out(profile)}


@router.patch("/me")
def update_profile(body: ProfilePatch, profile: MyMerchant, db: Db) -> dict[str, Any]:
    changes = body.model_dump(exclude_unset=True)
    if changes.get("shop_rule_id") is not None:
        rule = db.scalar(
            select(VerificationRequest).where(
                VerificationRequest.id == changes["shop_rule_id"],
                VerificationRequest.verifier_id == profile.owner_id,
            )
        )
        if rule is None:
            raise HTTPException(404, "Verification rule not found")
    for field in ("student_discount_percent", "category", "website", "description"):
        if field in changes and changes[field] is None:
            changes.pop(field)  # these are required columns: null means "unchanged"
    for field, value in changes.items():
        setattr(profile, field, value)
    db.flush()
    return {"merchant": merchant_out(profile)}

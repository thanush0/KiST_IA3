"""College / issuer registration. A new college is PENDING_VERIFICATION and cannot
issue trusted credentials until a platform administrator approves it."""

import re
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import Db, Zk
from ..domains import email_domain
from ..models import CollegeDocument, CollegeEmailDomain, Issuer, IssuerRoot, User
from ..security import encrypt_secret, hash_password
from ..uploads import read_documents
from ..zk import ZKWorker
from .auth import _clean_email, _clean_name, start_session

router = APIRouter(prefix="/api/colleges", tags=["colleges"])

COLLEGE_TYPES = (
    "University",
    "Deemed University",
    "Autonomous College",
    "Affiliated College",
    "Polytechnic",
    "Institute",
    "Other",
)


def _clean(value: str) -> str:
    return " ".join(value.split())


class CollegeRegistration(BaseModel):
    college_name: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=254)
    website: str = Field(max_length=200)
    address: str = Field(min_length=5, max_length=500)
    college_type: Literal[
        "University",
        "Deemed University",
        "Autonomous College",
        "Affiliated College",
        "Polytechnic",
        "Institute",
        "Other",
    ]
    affiliation: str = Field(min_length=2, max_length=300)
    accreditation: str = Field(default="", max_length=300)
    admin_name: str = Field(min_length=2, max_length=100)
    admin_designation: str = Field(min_length=2, max_length=100)
    contact_number: str = Field(max_length=20)
    password: str = Field(min_length=10, max_length=128)

    _college_name = field_validator("college_name", "address", "affiliation", "accreditation")(
        _clean
    )
    _email = field_validator("email")(_clean_email)
    _admin_name = field_validator("admin_name")(_clean_name)
    _designation = field_validator("admin_designation")(_clean)

    @field_validator("website")
    @classmethod
    def _website(cls, value: str) -> str:
        value = value.strip()
        if not re.match(r"^https?://[^\s/]+\.[^\s/]+(/\S*)?$", value, re.IGNORECASE):
            raise ValueError("Enter the official website, starting with http:// or https://")
        return value

    @field_validator("contact_number")
    @classmethod
    def _phone(cls, value: str) -> str:
        value = value.strip()
        if not re.match(r"^\+?[0-9][0-9 ()-]{6,18}$", value):
            raise ValueError("Enter a valid contact number")
        return value


def new_issuer_keys(zk: ZKWorker) -> tuple[uuid.UUID, dict[str, str], str]:
    issuer_id = uuid.uuid4()
    keys = zk.keygen()
    return issuer_id, keys, encrypt_secret(keys["privateKey"], str(issuer_id))


@router.get("/types")
def college_types() -> dict[str, Any]:
    return {"types": list(COLLEGE_TYPES)}


@router.post("/register", status_code=201)
def register_college(
    form: Annotated[CollegeRegistration, Form()],
    documents: Annotated[list[UploadFile], File()],
    db: Db,
    zk: Zk,
    response: Response,
) -> dict[str, Any]:
    # Validate files before doing any expensive work or touching the database.
    valid_documents = read_documents(documents)
    domain = email_domain(form.email)
    if db.scalar(select(CollegeEmailDomain.id).where(CollegeEmailDomain.domain == domain)):
        raise HTTPException(409, "This email domain is already claimed by a college application")

    user = User(
        email=form.email,
        name=form.admin_name,
        role="college",
        password_hash=hash_password(form.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists") from None

    issuer_id, keys, encrypted_key = new_issuer_keys(zk)
    issuer = Issuer(
        id=issuer_id,
        owner_id=user.id,
        name=form.college_name,
        description="",
        website=form.website,
        pubkey_ax=keys["ax"],
        pubkey_ay=keys["ay"],
        encrypted_private_key=encrypted_key,
        tree_root=zk.merkle_root([]),
        status="PENDING_VERIFICATION",
        email=form.email,
        address=form.address,
        college_type=form.college_type,
        affiliation=form.affiliation,
        accreditation=form.accreditation or None,
        admin_name=form.admin_name,
        admin_designation=form.admin_designation,
        contact_number=form.contact_number,
    )
    db.add(issuer)
    db.flush()
    db.add(CollegeEmailDomain(issuer_id=issuer.id, domain=domain))
    try:
        # The preflight check gives a useful normal response.  This flush makes
        # the database's unique constraint handle concurrent registrations too.
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "This email domain is already claimed by a college application"
        ) from None
    db.add(IssuerRoot(issuer_id=issuer.id, root=issuer.tree_root, epoch=0))
    for doc in valid_documents:
        db.add(
            CollegeDocument(
                issuer_id=issuer.id,
                filename=doc.filename,
                content_type=doc.content_type,
                size=doc.size,
                sha256=doc.sha256,
                data=doc.data,
            )
        )
    session = start_session(db, response, user)
    return {**session, "status": issuer.status}

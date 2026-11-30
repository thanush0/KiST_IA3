import logging
import time
import uuid
from datetime import UTC, date, datetime
from datetime import time as dtime
from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from .. import invitations as inv_service
from .. import mailer
from ..bulk import CsvError, parse_csv
from ..config import get_settings
from ..deps import ApprovedIssuer, CollegeUser, Db, MyIssuer, Zk
from ..encoding import (
    NEVER_EXPIRES,
    EncodingError,
    encode_attributes,
    schema_hash,
    validate_fields,
)
from ..models import (
    ClaimEvent,
    CollegeEmailDomain,
    Credential,
    CredentialClaimInvitation,
    CredentialSchema,
    Issuer,
    VerificationRequest,
    utcnow,
)
from ..registry import refresh_root
from ..security import clean_email
from ..serializers import credential_issuer_view, issuer_public, schema_out

router = APIRouter(prefix="/api/issuer", tags=["issuer"])
log = logging.getLogger("proofpass.issuer")


def _clean(value: str) -> str:
    return " ".join(value.split())


class IssuerPatch(BaseModel):
    """The college name is part of what the administrator vetted, so it is not editable."""

    description: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=200)

    @field_validator("website")
    @classmethod
    def _website(cls, value: str) -> str:
        value = value.strip()
        if value and not value.lower().startswith(("https://", "http://")):
            raise ValueError("Website must start with http:// or https://")
        return value


class SchemaIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    fields: list[dict[str, Any]] = Field(min_length=1, max_length=4)

    _name = field_validator("name")(_clean)


class CredentialIn(BaseModel):
    schema_id: uuid.UUID
    # The student's email: only an account with this (verified) address can claim.
    recipient_email: str = Field(max_length=254)
    # Optional display name for the issuer's own list; defaults to the email.
    recipient: str = Field(default="", max_length=200)
    attributes: dict[str, Any]
    expires_on: date | None = None

    _recipient = field_validator("recipient")(_clean)
    _recipient_email = field_validator("recipient_email")(clean_email)


class ReinviteIn(BaseModel):
    recipient_email: str | None = Field(default=None, max_length=254)

    _recipient_email = field_validator("recipient_email")(
        lambda value: clean_email(value) if value else None
    )


class RevokeIn(BaseModel):
    reason: str = Field(default="", max_length=300)


def _issuer_out(db: Db, issuer: Issuer) -> dict[str, Any]:
    counts = dict(
        db.execute(
            select(Credential.status, func.count())
            .where(Credential.issuer_id == issuer.id)
            .group_by(Credential.status)
        ).all()
    )
    email_domains = db.scalars(
        select(CollegeEmailDomain)
        .where(CollegeEmailDomain.issuer_id == issuer.id)
        .order_by(CollegeEmailDomain.created_at.desc(), CollegeEmailDomain.id.desc())
    ).all()
    return {
        **issuer_public(issuer),
        "email_domains": [
            {
                "id": str(domain.id),
                "domain": domain.domain,
                "status": domain.status,
                "status_reason": domain.status_reason,
                "created_at": domain.created_at.isoformat(),
                "reviewed_at": domain.reviewed_at.isoformat() if domain.reviewed_at else None,
            }
            for domain in email_domains
        ],
        "tree_root": issuer.tree_root,
        "status": issuer.status,
        "status_reason": issuer.status_reason,
        "reviewed_at": issuer.reviewed_at.isoformat() if issuer.reviewed_at else None,
        "application": {
            "email": issuer.email,
            "address": issuer.address,
            "college_type": issuer.college_type,
            "affiliation": issuer.affiliation,
            "accreditation": issuer.accreditation,
            "admin_name": issuer.admin_name,
            "admin_designation": issuer.admin_designation,
            "contact_number": issuer.contact_number,
        },
        "created_at": issuer.created_at.isoformat(),
        "stats": {
            "offered": counts.get("offered", 0),
            "active": counts.get("active", 0),
            "revoked": counts.get("revoked", 0),
        },
    }


@router.get("")
def get_issuer(issuer: MyIssuer, db: Db) -> dict[str, Any]:
    return {"issuer": _issuer_out(db, issuer)}


@router.patch("")
def update_issuer(body: IssuerPatch, issuer: MyIssuer, db: Db) -> dict[str, Any]:
    issuer.description = " ".join(body.description.split())
    issuer.website = body.website
    return {"issuer": _issuer_out(db, issuer)}


# ---- schemas ----


@router.get("/schemas")
def list_schemas(issuer: MyIssuer, db: Db) -> dict[str, Any]:
    schemas = db.scalars(
        select(CredentialSchema)
        .where(CredentialSchema.issuer_id == issuer.id)
        .order_by(CredentialSchema.created_at)
    ).all()
    return {"schemas": [schema_out(s) for s in schemas]}


@router.post("/schemas", status_code=201)
def create_schema(body: SchemaIn, issuer: ApprovedIssuer, db: Db) -> dict[str, Any]:
    try:
        fields = validate_fields(body.fields)
    except EncodingError as exc:
        raise HTTPException(422, str(exc)) from exc
    schema = CredentialSchema(
        issuer_id=issuer.id,
        name=body.name,
        description=body.description.strip(),
        fields=fields,
        schema_hash=schema_hash(str(issuer.id), body.name, fields),
    )
    db.add(schema)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "You already have a credential type with this name") from None
    return {"schema": schema_out(schema)}


@router.delete("/schemas/{schema_id}", status_code=204)
def delete_schema(schema_id: uuid.UUID, issuer: MyIssuer, db: Db) -> None:
    schema = db.scalar(
        select(CredentialSchema).where(
            CredentialSchema.id == schema_id, CredentialSchema.issuer_id == issuer.id
        )
    )
    if schema is None:
        raise HTTPException(404, "Credential type not found")
    in_use = db.scalar(
        select(Credential.id).where(Credential.schema_id == schema.id).limit(1)
    ) or db.scalar(
        select(VerificationRequest.id).where(VerificationRequest.schema_id == schema.id).limit(1)
    )
    if in_use:
        raise HTTPException(
            409, "This credential type is used by credentials or verification requests"
        )
    db.delete(schema)


# ---- credentials ----


def _own_credential(db: Db, issuer: Issuer, credential_id: uuid.UUID) -> Credential:
    cred = db.scalar(
        select(Credential)
        .where(Credential.id == credential_id, Credential.issuer_id == issuer.id)
        .with_for_update()
    )
    if cred is None:
        raise HTTPException(404, "Credential not found")
    return cred


def _latest_invitations(
    db: Db, credential_ids: list[uuid.UUID]
) -> dict[uuid.UUID, CredentialClaimInvitation]:
    latest: dict[uuid.UUID, CredentialClaimInvitation] = {}
    if not credential_ids:
        return latest
    rows = db.scalars(
        select(CredentialClaimInvitation)
        .where(CredentialClaimInvitation.credential_id.in_(credential_ids))
        .order_by(CredentialClaimInvitation.created_at.asc())
    )
    for inv in rows:  # ascending, so later rows overwrite earlier ones
        latest[inv.credential_id] = inv
    return latest


@router.get("/credentials")
def list_credentials(
    issuer: MyIssuer,
    db: Db,
    status: str | None = Query(default=None, pattern="^(offered|active|revoked)$"),
) -> dict[str, Any]:
    query = select(Credential).where(Credential.issuer_id == issuer.id)
    if status:
        query = query.where(Credential.status == status)
    creds = db.scalars(query.order_by(Credential.created_at.desc()).limit(500)).all()
    invitations = _latest_invitations(db, [c.id for c in creds])
    return {"credentials": [credential_issuer_view(c, invitations.get(c.id)) for c in creds]}


def _expiry_from(expires_on: date | None) -> int:
    if expires_on is None:
        return NEVER_EXPIRES
    # valid through the end of the chosen day (UTC)
    expiry = int(datetime.combine(expires_on, dtime.max, tzinfo=UTC).timestamp())
    if expiry <= time.time():
        raise HTTPException(422, "Expiry date must be in the future")
    return expiry


def _own_schema(db: Db, issuer: Issuer, schema_id: uuid.UUID) -> CredentialSchema:
    schema = db.scalar(
        select(CredentialSchema).where(
            CredentialSchema.id == schema_id, CredentialSchema.issuer_id == issuer.id
        )
    )
    if schema is None:
        raise HTTPException(404, "Credential type not found")
    return schema


@router.post("/credentials", status_code=201)
def create_offer(body: CredentialIn, issuer: ApprovedIssuer, db: Db) -> dict[str, Any]:
    schema = _own_schema(db, issuer, body.schema_id)
    try:
        attributes, attr_values = encode_attributes(schema.fields, body.attributes)
    except EncodingError as exc:
        raise HTTPException(422, str(exc)) from exc

    cred = Credential(
        issuer_id=issuer.id,
        schema_id=schema.id,
        recipient=body.recipient or body.recipient_email,
        attributes=attributes,
        attr_values=attr_values,
        expiry=_expiry_from(body.expires_on),
    )
    db.add(cred)
    db.flush()
    invitation, token = inv_service.create_invitation(db, cred, body.recipient_email)
    db.commit()  # the link is only mailed once it exists in the database
    inv_service.deliver(invitation, token, issuer.name)
    return {"credential": credential_issuer_view(cred, invitation)}


@router.post("/credentials/{credential_id}/invitations", status_code=201)
def reinvite(
    credential_id: uuid.UUID, body: ReinviteIn, issuer: ApprovedIssuer, db: Db
) -> dict[str, Any]:
    """Sends a fresh invitation for an unclaimed credential (replacing any open one)."""
    cred = _own_credential(db, issuer, credential_id)
    if cred.status != "offered":
        raise HTTPException(409, "Only unclaimed credentials can be invited again")
    email = body.recipient_email
    if email is None:
        previous = _latest_invitations(db, [cred.id]).get(cred.id)
        if previous is None:
            raise HTTPException(422, "Enter the student's email address")
        email = previous.invited_email
    invitation, token = inv_service.create_invitation(db, cred, email)
    db.commit()
    inv_service.deliver(invitation, token, issuer.name)
    return {"credential": credential_issuer_view(cred, invitation)}


def _own_invitation(db: Db, issuer: Issuer, invitation_id: uuid.UUID) -> CredentialClaimInvitation:
    inv = db.scalar(
        select(CredentialClaimInvitation)
        .where(
            CredentialClaimInvitation.id == invitation_id,
            CredentialClaimInvitation.issuer_id == issuer.id,
        )
        .with_for_update()
    )
    if inv is None:
        raise HTTPException(404, "Invitation not found")
    return inv


@router.get("/invitations/{invitation_id}")
def get_invitation(invitation_id: uuid.UUID, issuer: MyIssuer, db: Db) -> dict[str, Any]:
    inv = _own_invitation(db, issuer, invitation_id)
    events = db.scalars(
        select(ClaimEvent)
        .where(ClaimEvent.invitation_id == inv.id)
        .order_by(ClaimEvent.created_at.asc())
        .limit(100)
    ).all()
    return {
        "invitation": inv_service.invitation_out(inv),
        "events": [
            {
                "type": e.event_type,
                "at": e.created_at.isoformat(),
                "reason": (e.detail or {}).get("reason"),
            }
            for e in events
        ],
    }


@router.post("/invitations/{invitation_id}/cancel")
def cancel_invitation(invitation_id: uuid.UUID, issuer: MyIssuer, db: Db) -> dict[str, Any]:
    inv = _own_invitation(db, issuer, invitation_id)
    inv_service.cancel(db, inv)
    return {"invitation": inv_service.invitation_out(inv)}


@router.post("/credentials/bulk")
def bulk_issue(
    issuer: ApprovedIssuer,
    db: Db,
    file: UploadFile,
    schema_id: Annotated[uuid.UUID, Form()],
    expires_on: Annotated[date | None, Form()] = None,
) -> dict[str, Any]:
    """Issues one credential + invitation per valid CSV row; reports every row."""
    settings = get_settings()
    schema = _own_schema(db, issuer, schema_id)
    expiry = _expiry_from(expires_on)
    raw = file.file.read(settings.bulk_max_bytes + 1)
    if len(raw) > settings.bulk_max_bytes:
        raise HTTPException(413, f"The file is larger than {settings.bulk_max_bytes // 1024} KB")
    try:
        rows = parse_csv(raw, schema.fields, settings.bulk_max_rows)
    except CsvError as exc:
        raise HTTPException(422, str(exc)) from exc

    taken = set(
        db.scalars(
            select(CredentialClaimInvitation.invited_email)
            .join(Credential, Credential.id == CredentialClaimInvitation.credential_id)
            .where(
                Credential.issuer_id == issuer.id,
                Credential.schema_id == schema.id,
                (
                    (Credential.status == "active")
                    | (
                        (Credential.status == "offered")
                        & CredentialClaimInvitation.cancelled_at.is_(None)
                        & CredentialClaimInvitation.used_at.is_(None)
                    )
                ),
            )
        )
    )
    results: list[dict[str, Any]] = []
    created: list[tuple[dict[str, Any], CredentialClaimInvitation, str]] = []
    seen: set[str] = set()
    for row in rows:
        entry: dict[str, Any] = {
            "row": row.line,
            "email": mailer.mask_email(row.email) if row.email else None,
            "status": "invalid",
            "error": None,
            "credential_id": None,
            "delivery": None,
        }
        results.append(entry)
        if row.error or row.email is None or row.attributes is None:
            entry["error"] = row.error
            continue
        try:
            attributes, attr_values = encode_attributes(schema.fields, row.attributes)
        except EncodingError as exc:
            entry["error"] = str(exc)
            continue
        if row.email in seen or row.email in taken:
            entry["status"] = "duplicate"
            entry["error"] = (
                "Appears more than once in this file"
                if row.email in seen
                else "A credential of this type already exists for this student"
            )
            continue
        seen.add(row.email)
        try:
            with db.begin_nested():  # one failing row never undoes the others
                cred = Credential(
                    issuer_id=issuer.id,
                    schema_id=schema.id,
                    recipient=row.name,
                    attributes=attributes,
                    attr_values=attr_values,
                    expiry=expiry,
                )
                db.add(cred)
                db.flush()
                invitation, token = inv_service.create_invitation(db, cred, row.email)
        except Exception as exc:
            log.error("bulk issuance failed for row %s (%s)", row.line, type(exc).__name__)
            entry["status"] = "failed"
            entry["error"] = "Could not issue this row"
            continue
        entry["status"] = "issued"
        entry["credential_id"] = str(cred.id)
        created.append((entry, invitation, token))

    db.commit()  # links are mailed only after they exist in the database
    for entry, invitation, token in created:
        inv_service.deliver(invitation, token, issuer.name)
        entry["delivery"] = invitation.delivery_status

    summary = {
        key: sum(1 for r in results if r["status"] == key)
        for key in ("issued", "invalid", "duplicate", "failed")
    }
    return {"summary": {"total": len(results), **summary}, "rows": results}


@router.post("/credentials/{credential_id}/revoke")
def revoke_credential(
    credential_id: uuid.UUID, body: RevokeIn, user: CollegeUser, db: Db, zk: Zk
) -> dict[str, Any]:
    # Lock the issuer row first (same order as claiming) to serialise tree updates.
    issuer = db.scalar(select(Issuer).where(Issuer.owner_id == user.id).with_for_update())
    if issuer is None:
        raise HTTPException(404, "College profile not found")
    cred = _own_credential(db, issuer, credential_id)
    if cred.status != "active":
        raise HTTPException(409, "Only active credentials can be revoked")
    cred.status = "revoked"
    cred.revoked_at = utcnow()
    cred.revocation_reason = body.reason.strip() or None
    issuer.revocation_epoch += 1
    refresh_root(db, issuer, zk)
    return {"credential": credential_issuer_view(cred)}


@router.delete("/credentials/{credential_id}", status_code=204)
def cancel_offer(credential_id: uuid.UUID, issuer: MyIssuer, db: Db) -> None:
    cred = _own_credential(db, issuer, credential_id)
    if cred.status != "offered":
        raise HTTPException(409, "Only unclaimed offers can be cancelled - revoke it instead")
    for inv in _latest_invitations(db, [cred.id]).values():
        if inv.used_at is None and inv.cancelled_at is None:
            inv_service.cancel(db, inv)
    db.flush()
    db.delete(cred)

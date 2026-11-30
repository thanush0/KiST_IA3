import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


ROLES = ("student", "college", "merchant", "admin")
COLLEGE_STATUSES = ("PENDING_VERIFICATION", "APPROVED", "REJECTED", "SUSPENDED")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role in ('student', 'college', 'merchant', 'admin')", name="ck_user_role"),
    )

    id: Mapped[uuid.UUID] = _pk()
    # Fixed at account creation. Admins can only be provisioned from the server CLI.
    role: Mapped[str] = mapped_column(String(16), default="student", nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    # Poseidon(holderSecret); the secret itself never leaves the browser unencrypted.
    holder_commitment: Mapped[str | None] = mapped_column(String(80))
    # Holder secret encrypted in the browser with a password-derived key (opaque here).
    vault: Mapped[dict | None] = mapped_column(JSONB)
    # Set when the user proves control of the address via a mailed one-time link.
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set by a platform administrator: the account can neither sign in nor use a session.
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    suspended_reason: Mapped[str | None] = mapped_column(String(500))
    # The approved college that owns the student's verified email domain.
    # Nullable for existing accounts and all non-student roles.
    issuer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("issuers.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = _created()

    college: Mapped["Issuer | None"] = relationship(foreign_keys=[issuer_id])
    merchant_profile: Mapped["MerchantProfile | None"] = relationship(
        back_populates="owner", uselist=False, foreign_keys="MerchantProfile.owner_id"
    )


class EmailVerification(Base):
    """One-time email verification link; only the SHA-256 of the token is stored."""

    __tablename__ = "email_verifications"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class AuthSession(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[User] = relationship()


class Issuer(Base):
    """A college. Holds the signing key and, from registration on, the application
    that the platform administrator reviews."""

    __tablename__ = "issuers"
    __table_args__ = (
        CheckConstraint(
            "status in ('PENDING_VERIFICATION', 'APPROVED', 'REJECTED', 'SUSPENDED')",
            name="ck_issuer_status",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    website: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    pubkey_ax: Mapped[str] = mapped_column(String(80), nullable=False)
    pubkey_ay: Mapped[str] = mapped_column(String(80), nullable=False)
    encrypted_private_key: Mapped[str] = mapped_column(Text, nullable=False)
    tree_root: Mapped[str] = mapped_column(String(80), nullable=False)
    # Only APPROVED colleges may issue, and only their credentials verify.
    status: Mapped[str] = mapped_column(
        String(24), default="PENDING_VERIFICATION", nullable=False, index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(500))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Application details (nullable only for colleges created before this existed).
    email: Mapped[str | None] = mapped_column(String(254))
    address: Mapped[str | None] = mapped_column(String(500))
    college_type: Mapped[str | None] = mapped_column(String(60))
    affiliation: Mapped[str | None] = mapped_column(String(300))
    accreditation: Mapped[str | None] = mapped_column(String(300))
    admin_name: Mapped[str | None] = mapped_column(String(100))
    admin_designation: Mapped[str | None] = mapped_column(String(100))
    contact_number: Mapped[str | None] = mapped_column(String(20))
    # Bumped on every revocation; roots from older epochs are no longer accepted.
    revocation_epoch: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = _created()


class CollegeEmailDomain(Base):
    """A college-owned domain that requires a separate platform review."""

    __tablename__ = "college_email_domains"
    __table_args__ = (
        CheckConstraint(
            "status in ('PENDING', 'APPROVED', 'REJECTED')", name="ck_college_domain_status"
        ),
        # The application normalizes before persistence; the database invariant
        # prevents a bypass from defeating case-insensitive ownership.
        CheckConstraint("domain = lower(domain)", name="ck_college_domain_lowercase"),
    )

    id: Mapped[uuid.UUID] = _pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain: Mapped[str] = mapped_column(String(253), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(12), default="PENDING", nullable=False, index=True)
    status_reason: Mapped[str | None] = mapped_column(String(500))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()

    issuer: Mapped[Issuer] = relationship()
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewed_by])


class CollegeDocument(Base):
    """Supporting document uploaded with a college application (content-sniffed,
    size-limited, only ever served back as a download to administrators)."""

    __tablename__ = "college_documents"

    id: Mapped[uuid.UUID] = _pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(120), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    created_at: Mapped[datetime] = _created()


class AdminActionLog(Base):
    __tablename__ = "admin_action_logs"

    id: Mapped[uuid.UUID] = _pk()
    admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    target_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )

    admin: Mapped[User | None] = relationship()


class IssuerRoot(Base):
    __tablename__ = "issuer_roots"
    __table_args__ = (Index("ix_issuer_roots_lookup", "issuer_id", "root"),)

    id: Mapped[uuid.UUID] = _pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False
    )
    root: Mapped[str] = mapped_column(String(80), nullable=False)
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = _created()


class CredentialSchema(Base):
    __tablename__ = "credential_schemas"
    __table_args__ = (UniqueConstraint("issuer_id", "name", name="uq_schema_issuer_name"),)

    id: Mapped[uuid.UUID] = _pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    # [{"name": "date_of_birth", "label": "Date of birth", "type": "date"}, ...] (max 4)
    fields: Mapped[list] = mapped_column(JSONB, nullable=False)
    schema_hash: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    # An inactive type can no longer be issued or used in new rules and checks; credentials
    # already issued keep working. The name and fields are immutable (they are in the hash).
    active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    created_at: Mapped[datetime] = _created()

    issuer: Mapped[Issuer] = relationship()


class Credential(Base):
    __tablename__ = "credentials"
    __table_args__ = (
        CheckConstraint("status in ('offered', 'active', 'revoked')", name="ck_credential_status"),
        UniqueConstraint("issuer_id", "leaf_index", name="uq_credential_leaf"),
        Index("ix_credentials_issuer_status", "issuer_id", "status"),
    )

    id: Mapped[uuid.UUID] = _pk()
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False
    )
    schema_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credential_schemas.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    recipient: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="offered", nullable=False)
    attributes: Mapped[dict] = mapped_column(JSONB, nullable=False)  # human readable
    attr_values: Mapped[list] = mapped_column(JSONB, nullable=False)  # 4 circuit values
    expiry: Mapped[int] = mapped_column(BigInteger, nullable=False)  # unix seconds
    salt: Mapped[str | None] = mapped_column(String(80))
    cred_hash: Mapped[str | None] = mapped_column(String(80))
    signature: Mapped[dict | None] = mapped_column(JSONB)
    holder_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    leaf_index: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = _created()
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revocation_reason: Mapped[str | None] = mapped_column(String(300))

    issuer: Mapped[Issuer] = relationship()
    schema: Mapped[CredentialSchema] = relationship()


class VerificationRequest(Base):
    __tablename__ = "verification_requests"

    id: Mapped[uuid.UUID] = _pk()
    verifier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    schema_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credential_schemas.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    # [{"field": "date_of_birth", "op": "age_gte", "value": 18}, ...]
    predicates: Mapped[list] = mapped_column(JSONB, nullable=False)
    scope: Mapped[str] = mapped_column(String(80), nullable=False)
    # When true each credential can be presented to this request only once.
    single_use: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = _created()

    verifier: Mapped[User] = relationship()
    schema: Mapped[CredentialSchema] = relationship()


class Challenge(Base):
    __tablename__ = "challenges"

    id: Mapped[uuid.UUID] = _pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("verification_requests.id", ondelete="CASCADE"), nullable=False
    )
    nonce: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    issued_time: Mapped[int] = mapped_column(BigInteger, nullable=False)  # unix seconds
    lower: Mapped[list] = mapped_column(JSONB, nullable=False)
    upper: Mapped[list] = mapped_column(JSONB, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


class Presentation(Base):
    __tablename__ = "presentations"
    __table_args__ = (Index("ix_presentations_request", "request_id", "verified_at"),)

    id: Mapped[uuid.UUID] = _pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("verification_requests.id", ondelete="CASCADE"), nullable=False
    )
    nullifier: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    receipt_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    verified_at: Mapped[datetime] = _created()

    request: Mapped[VerificationRequest] = relationship()


INVITATION_DELIVERY = ("pending", "sent", "failed")
CLAIM_EVENT_TYPES = (
    "invitation_created",
    "claim_succeeded",
    "claim_rejected",
    "invitation_expired",
    "invitation_cancelled",
    "reuse_attempt",
    "wrong_student_attempt",
)


class CredentialClaimInvitation(Base):
    """Lets the intended student claim one offered credential.

    The plaintext token exists only in the email (and the issuer's one-time
    response path); the database holds its SHA-256.
    """

    __tablename__ = "credential_claim_invitations"
    __table_args__ = (
        CheckConstraint("length(token_hash) = 64", name="ck_invitation_hash_length"),
        CheckConstraint(
            "used_at is null or cancelled_at is null", name="ck_invitation_not_used_and_cancelled"
        ),
        CheckConstraint(
            "delivery_status in ('pending', 'sent', 'failed')", name="ck_invitation_delivery"
        ),
        # at most one live invitation per credential, and at most one successful claim
        Index(
            "uq_invitation_one_open_per_credential",
            "credential_id",
            unique=True,
            postgresql_where=text("used_at is null and cancelled_at is null"),
        ),
        Index(
            "uq_invitation_one_claim_per_credential",
            "credential_id",
            unique=True,
            postgresql_where=text("used_at is not null"),
        ),
        Index("ix_invitations_issuer_created", "issuer_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    credential_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("credentials.id", ondelete="CASCADE"), nullable=False, index=True
    )
    issuer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    invited_email: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _created()
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claimed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_status: Mapped[str] = mapped_column(String(10), default="pending", nullable=False)

    credential: Mapped[Credential] = relationship()
    issuer: Mapped[Issuer] = relationship()


class ClaimEvent(Base):
    """Append-only audit trail of invitation activity. Holds no credential attributes."""

    __tablename__ = "claim_events"
    __table_args__ = (
        CheckConstraint(
            "event_type in ('invitation_created', 'claim_succeeded', 'claim_rejected', "
            "'invitation_expired', 'invitation_cancelled', 'reuse_attempt', "
            "'wrong_student_attempt')",
            name="ck_claim_event_type",
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    invitation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("credential_claim_invitations.id", ondelete="SET NULL"), index=True
    )
    credential_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="SET NULL"), index=True
    )
    issuer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("issuers.id", ondelete="SET NULL"), index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    detail: Mapped[dict | None] = mapped_column(JSONB)  # short reason codes only
    created_at: Mapped[datetime] = _created()


MERCHANT_CATEGORIES = (
    "Retail",
    "Food & drink",
    "Software",
    "Education",
    "Travel",
    "Entertainment",
    "Other",
)
CHECK_STATUSES = ("PENDING", "ELIGIBLE", "NOT_ELIGIBLE", "CANCELLED")


class MerchantProfile(Base):
    """A business that wants to verify student eligibility. Registering never makes a
    merchant trusted: only APPROVED merchants can create rules or verification checks."""

    __tablename__ = "merchant_profiles"
    __table_args__ = (
        CheckConstraint(
            "status in ('PENDING_VERIFICATION', 'APPROVED', 'REJECTED', 'SUSPENDED')",
            name="ck_merchant_status",
        ),
        CheckConstraint(
            "student_discount_percent between 1 and 90", name="ck_merchant_discount_percent"
        ),
    )

    id: Mapped[uuid.UUID] = _pk()
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    business_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    website: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="Other", nullable=False)
    # Same lifecycle as colleges; SUSPENDED is the "inactive" state.
    status: Mapped[str] = mapped_column(
        String(24), default="PENDING_VERIFICATION", nullable=False, index=True
    )
    status_reason: Mapped[str | None] = mapped_column(String(500))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Demonstration shop: which rule decides "student discount" and how big it is.
    shop_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("verification_requests.id", ondelete="SET NULL")
    )
    student_discount_percent: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    owner: Mapped[User] = relationship(foreign_keys=[owner_id], back_populates="merchant_profile")


class VerificationCheck(Base):
    """One eligibility check for one student interaction.

    Created by the merchant (or by the demo shop on its behalf). The nonce, the time
    and the claim bounds are generated and fixed by the server; the student's wallet
    can only answer them. Stores the outcome and non-sensitive audit data only: never
    credential attributes, names or the proof itself."""

    __tablename__ = "verification_checks"
    __table_args__ = (
        CheckConstraint(
            "status in ('PENDING', 'ELIGIBLE', 'NOT_ELIGIBLE', 'CANCELLED')",
            name="ck_check_status",
        ),
        CheckConstraint("source in ('api', 'shop')", name="ck_check_source"),
        Index("ix_checks_merchant_created", "merchant_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    merchant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchant_profiles.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("verification_requests.id", ondelete="SET NULL")
    )
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)  # snapshot for history
    reference: Mapped[str | None] = mapped_column(String(64))  # merchant's own order id
    nonce: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    issued_time: Mapped[int] = mapped_column(BigInteger, nullable=False)
    lower: Mapped[list] = mapped_column(JSONB, nullable=False)
    upper: Mapped[list] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", nullable=False)
    reason: Mapped[str | None] = mapped_column(String(32))
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # "api": created by the merchant's own server; "shop": the demonstration shop.
    source: Mapped[str] = mapped_column(
        String(8), default="api", server_default="api", nullable=False
    )
    created_at: Mapped[datetime] = _created()
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    merchant: Mapped[MerchantProfile] = relationship()
    request: Mapped[VerificationRequest | None] = relationship()

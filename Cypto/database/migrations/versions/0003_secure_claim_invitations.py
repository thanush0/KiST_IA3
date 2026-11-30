"""secure claim invitations, claim events, email verification

Replaces the plaintext credentials.claim_code with hashed, expiring, email-bound
invitations. Non-destructive for credentials: claimed and revoked credentials are
untouched, offered credentials are kept (their old plaintext codes are wiped, so
the issuer re-invites the student). Old codes are never copied into the new table.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

EVENT_TYPES = (
    "invitation_created",
    "claim_succeeded",
    "claim_rejected",
    "invitation_expired",
    "invitation_cancelled",
    "reuse_attempt",
    "wrong_student_attempt",
)


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True)))

    op.create_table(
        "email_verifications",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_email_verifications_user_id", "email_verifications", ["user_id"])

    op.create_table(
        "credential_claim_invitations",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "credential_id",
            sa.UUID(),
            sa.ForeignKey("credentials.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "issuer_id", sa.UUID(), sa.ForeignKey("issuers.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("invited_email", sa.String(254), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("claimed_by", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("delivery_status", sa.String(10), nullable=False, server_default="pending"),
        sa.CheckConstraint("length(token_hash) = 64", name="ck_invitation_hash_length"),
        sa.CheckConstraint(
            "used_at is null or cancelled_at is null", name="ck_invitation_not_used_and_cancelled"
        ),
        sa.CheckConstraint(
            "delivery_status in ('pending', 'sent', 'failed')", name="ck_invitation_delivery"
        ),
    )
    op.alter_column("credential_claim_invitations", "delivery_status", server_default=None)
    op.create_index(
        "ix_credential_claim_invitations_credential_id",
        "credential_claim_invitations",
        ["credential_id"],
    )
    op.create_index(
        "ix_credential_claim_invitations_invited_email",
        "credential_claim_invitations",
        ["invited_email"],
    )
    op.create_index(
        "ix_invitations_issuer_created",
        "credential_claim_invitations",
        ["issuer_id", "created_at"],
    )
    op.create_index(
        "uq_invitation_one_open_per_credential",
        "credential_claim_invitations",
        ["credential_id"],
        unique=True,
        postgresql_where=sa.text("used_at is null and cancelled_at is null"),
    )
    op.create_index(
        "uq_invitation_one_claim_per_credential",
        "credential_claim_invitations",
        ["credential_id"],
        unique=True,
        postgresql_where=sa.text("used_at is not null"),
    )

    op.create_table(
        "claim_events",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "invitation_id",
            sa.UUID(),
            sa.ForeignKey("credential_claim_invitations.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "credential_id", sa.UUID(), sa.ForeignKey("credentials.id", ondelete="SET NULL")
        ),
        sa.Column("issuer_id", sa.UUID(), sa.ForeignKey("issuers.id", ondelete="SET NULL")),
        sa.Column("user_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type in ({})".format(", ".join(f"'{t}'" for t in EVENT_TYPES)),
            name="ck_claim_event_type",
        ),
    )
    op.create_index("ix_claim_events_invitation_id", "claim_events", ["invitation_id"])
    op.create_index("ix_claim_events_credential_id", "claim_events", ["credential_id"])
    op.create_index("ix_claim_events_issuer_id", "claim_events", ["issuer_id"])

    # Plaintext claim codes are retired. Nothing is copied into the hashed table:
    # unclaimed offers keep their record but have no invitation until re-invited.
    op.execute("UPDATE credentials SET claim_code = NULL")
    op.drop_column("credentials", "claim_code")


def downgrade() -> None:
    # Old plaintext codes cannot be recovered; offers return without a code.
    op.add_column("credentials", sa.Column("claim_code", sa.String(64), unique=True))
    op.drop_table("claim_events")
    op.drop_table("credential_claim_invitations")
    op.drop_table("email_verifications")
    op.drop_column("users", "email_verified_at")

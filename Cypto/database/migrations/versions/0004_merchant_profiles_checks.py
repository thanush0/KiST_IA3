"""merchant profiles and verification checks

Adds the merchant business profile (reviewed by a platform administrator like a
college) and the per-interaction verification check with its server-generated nonce.

Existing merchant accounts get a PENDING_VERIFICATION profile built from their account
name and email: nobody becomes trusted by migration, an administrator has to approve
them. Existing verification requests, presentations and receipts are untouched.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "merchant_profiles",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "owner_id",
            sa.UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("business_name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(500), nullable=False, server_default=""),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("website", sa.String(200), nullable=False, server_default=""),
        sa.Column("category", sa.String(40), nullable=False, server_default="Other"),
        sa.Column(
            "status", sa.String(24), nullable=False, server_default="PENDING_VERIFICATION"
        ),
        sa.Column("status_reason", sa.String(500)),
        sa.Column("reviewed_by", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "shop_rule_id",
            sa.UUID(),
            sa.ForeignKey("verification_requests.id", ondelete="SET NULL"),
        ),
        sa.Column("student_discount_percent", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status in ('PENDING_VERIFICATION', 'APPROVED', 'REJECTED', 'SUSPENDED')",
            name="ck_merchant_status",
        ),
        sa.CheckConstraint(
            "student_discount_percent between 1 and 90", name="ck_merchant_discount_percent"
        ),
    )
    op.create_index("ix_merchant_profiles_status", "merchant_profiles", ["status"])

    op.create_table(
        "verification_checks",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "merchant_id",
            sa.UUID(),
            sa.ForeignKey("merchant_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "request_id",
            sa.UUID(),
            sa.ForeignKey("verification_requests.id", ondelete="SET NULL"),
        ),
        sa.Column("rule_name", sa.String(100), nullable=False),
        sa.Column("reference", sa.String(64)),
        sa.Column("nonce", sa.String(80), nullable=False, unique=True),
        sa.Column("issued_time", sa.BigInteger(), nullable=False),
        sa.Column("lower", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("upper", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="PENDING"),
        sa.Column("reason", sa.String(32)),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status in ('PENDING', 'ELIGIBLE', 'NOT_ELIGIBLE', 'CANCELLED')",
            name="ck_check_status",
        ),
    )
    op.create_index("ix_verification_checks_expires_at", "verification_checks", ["expires_at"])
    op.create_index(
        "ix_checks_merchant_created", "verification_checks", ["merchant_id", "created_at"]
    )

    # Existing merchants keep their account and requests but must be approved.
    op.execute(
        """
        INSERT INTO merchant_profiles
            (id, owner_id, business_name, email, status, created_at, updated_at)
        SELECT gen_random_uuid(), id, name, email, 'PENDING_VERIFICATION', now(), now()
        FROM users WHERE role = 'merchant'
        """
    )


def downgrade() -> None:
    # Checks and profiles are dropped; requests, presentations and receipts remain.
    op.drop_table("verification_checks")
    op.drop_table("merchant_profiles")

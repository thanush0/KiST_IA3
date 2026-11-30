"""college email domain review workflow

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "college_email_domains",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issuer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("domain", sa.String(length=253), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="PENDING"),
        sa.Column("status_reason", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status in ('PENDING', 'APPROVED', 'REJECTED')",
            name="ck_college_domain_status",
        ),
        sa.CheckConstraint("domain = lower(domain)", name="ck_college_domain_lowercase"),
        sa.ForeignKeyConstraint(["issuer_id"], ["issuers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("domain"),
    )
    op.create_index("ix_college_email_domains_issuer_id", "college_email_domains", ["issuer_id"])
    op.create_index("ix_college_email_domains_status", "college_email_domains", ["status"])


def downgrade() -> None:
    op.drop_index("ix_college_email_domains_status", table_name="college_email_domains")
    op.drop_index("ix_college_email_domains_issuer_id", table_name="college_email_domains")
    op.drop_table("college_email_domains")

"""roles, college applications, admin audit log

Non-destructive: existing accounts are classified by what they already own and
existing colleges become PENDING_VERIFICATION (an administrator must approve them).

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("role", sa.String(16), nullable=False, server_default="student")
    )
    op.create_index("ix_users_role", "users", ["role"])
    op.create_check_constraint(
        "ck_user_role", "users", "role in ('student', 'college', 'merchant', 'admin')"
    )
    # Accounts that already run a college or verify credentials keep working in that role.
    op.execute("UPDATE users SET role = 'college' WHERE id IN (SELECT owner_id FROM issuers)")
    op.execute(
        "UPDATE users SET role = 'merchant' WHERE role = 'student' "
        "AND id IN (SELECT verifier_id FROM verification_requests)"
    )
    op.alter_column("users", "role", server_default=None)

    op.add_column(
        "issuers",
        sa.Column(
            "status", sa.String(24), nullable=False, server_default="PENDING_VERIFICATION"
        ),
    )
    op.alter_column("issuers", "status", server_default=None)
    op.create_index("ix_issuers_status", "issuers", ["status"])
    op.create_check_constraint(
        "ck_issuer_status",
        "issuers",
        "status in ('PENDING_VERIFICATION', 'APPROVED', 'REJECTED', 'SUSPENDED')",
    )
    op.add_column("issuers", sa.Column("status_reason", sa.String(500), nullable=True))
    op.add_column(
        "issuers",
        sa.Column("reviewed_by", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.add_column("issuers", sa.Column("reviewed_at", sa.DateTime(timezone=True)))
    for name, length in [
        ("email", 254),
        ("address", 500),
        ("college_type", 60),
        ("affiliation", 300),
        ("accreditation", 300),
        ("admin_name", 100),
        ("admin_designation", 100),
        ("contact_number", 20),
    ]:
        op.add_column("issuers", sa.Column(name, sa.String(length), nullable=True))

    op.create_table(
        "college_documents",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "issuer_id",
            sa.UUID(),
            sa.ForeignKey("issuers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(120), nullable=False),
        sa.Column("content_type", sa.String(40), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_college_documents_issuer_id", "college_documents", ["issuer_id"])

    op.create_table(
        "admin_action_logs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("admin_id", sa.UUID(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.UUID()),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admin_action_logs_admin_id", "admin_action_logs", ["admin_id"])
    op.create_index("ix_admin_action_logs_created_at", "admin_action_logs", ["created_at"])


def downgrade() -> None:
    op.drop_table("admin_action_logs")
    op.drop_table("college_documents")
    for name in [
        "contact_number",
        "admin_designation",
        "admin_name",
        "accreditation",
        "affiliation",
        "college_type",
        "address",
        "email",
        "reviewed_at",
        "reviewed_by",
        "status_reason",
    ]:
        op.drop_column("issuers", name)
    op.drop_constraint("ck_issuer_status", "issuers")
    op.drop_index("ix_issuers_status", "issuers")
    op.drop_column("issuers", "status")
    op.drop_constraint("ck_user_role", "users")
    op.drop_index("ix_users_role", "users")
    op.drop_column("users", "role")

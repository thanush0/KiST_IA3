"""associate student accounts with their college issuer

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("issuer_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_issuer_id_issuers",
        "users",
        "issuers",
        ["issuer_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_users_issuer_id", "users", ["issuer_id"], unique=False)
    # Backfill only unambiguous, explicitly approved domain -> approved issuer matches.
    # Existing users are retained; unmatched legacy accounts remain unassociated for review.
    op.execute(
        """
        UPDATE users AS u
        SET issuer_id = d.issuer_id
        FROM college_email_domains AS d
        JOIN issuers AS i ON i.id = d.issuer_id
        WHERE u.role = 'student'
          AND lower(split_part(u.email, '@', 2)) = d.domain
          AND d.status = 'APPROVED'
          AND i.status = 'APPROVED'
        """
    )


def downgrade() -> None:
    op.drop_index("ix_users_issuer_id", table_name="users")
    op.drop_constraint("fk_users_issuer_id_issuers", "users", type_="foreignkey")
    op.drop_column("users", "issuer_id")

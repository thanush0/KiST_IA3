"""role dashboards: account suspension, schema activation, check source and holder

* users.suspended_at / suspended_reason - lets a platform administrator suspend any
  non-admin account (it can no longer sign in and its sessions stop working).
* credential_schemas.active - a college can retire a credential type without deleting
  it; existing credentials keep working.
* verification_checks.source - "api" or "shop", so merchants can see demo-shop discount usage.

Nothing is deleted or rewritten: every new column is nullable or has a default.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("suspended_reason", sa.String(500), nullable=True))

    op.add_column(
        "credential_schemas",
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )

    op.add_column(
        "verification_checks",
        sa.Column("source", sa.String(8), nullable=False, server_default="api"),
    )
    op.create_check_constraint(
        "ck_check_source", "verification_checks", "source in ('api', 'shop')"
    )

def downgrade() -> None:
    op.drop_constraint(
        "ck_check_source", "verification_checks", type_="check"
    )
    op.drop_column("verification_checks", "source")
    op.drop_column("credential_schemas", "active")
    op.drop_column("users", "suspended_reason")
    op.drop_column("users", "suspended_at")

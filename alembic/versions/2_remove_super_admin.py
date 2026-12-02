"""remove super admin flag

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("users", "is_super_admin")


def downgrade() -> None:
    op.add_column("users", sa.Column("is_super_admin", sa.Boolean(),
                                     server_default=sa.text("(false)"), nullable=False))


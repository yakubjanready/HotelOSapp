"""menu_items: add availability + image

Revision ID: 0010_menu_attrs
Revises: 0009_quiet_zone
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0010_menu_attrs"
down_revision = "0009_quiet_zone"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "menu_items",
        sa.Column("available", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column("menu_items", sa.Column("image_url", sa.String(length=300), nullable=True))


def downgrade() -> None:
    op.drop_column("menu_items", "image_url")
    op.drop_column("menu_items", "available")

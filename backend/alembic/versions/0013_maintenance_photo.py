"""maintenance_requests: optional completion photo

Revision ID: 0013_maintenance_photo
Revises: 0012_shifts_warnings
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0013_maintenance_photo"
down_revision = "0012_shifts_warnings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "maintenance_requests", sa.Column("photo_media_id", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("maintenance_requests", "photo_media_id")

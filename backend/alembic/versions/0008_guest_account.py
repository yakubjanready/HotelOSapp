"""reception: link a reservation to its temporary guest account

Revision ID: 0008_guest_account
Revises: 0007_media
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_guest_account"
down_revision = "0007_media"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "reservations", sa.Column("guest_user_id", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "reservations", sa.Column("guest_login", sa.String(length=60), nullable=True)
    )
    op.create_index("ix_reservations_guest_user_id", "reservations", ["guest_user_id"])


def downgrade() -> None:
    op.drop_index("ix_reservations_guest_user_id", table_name="reservations")
    op.drop_column("reservations", "guest_login")
    op.drop_column("reservations", "guest_user_id")

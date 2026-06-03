"""rooms: add quiet_zone attribute (away from elevator/stairs/exit)

Revision ID: 0009_quiet_zone
Revises: 0008_guest_account
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0009_quiet_zone"
down_revision = "0008_guest_account"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "rooms",
        sa.Column("quiet_zone", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    # Backfill existing inventory: rooms in the middle of the corridor (indices
    # 4, 5, 8, 9) are away from the elevator (1, 2, 6) and the end stairwell/exit.
    op.execute("UPDATE rooms SET quiet_zone = TRUE WHERE (room_no % 100) IN (4, 5, 8, 9)")


def downgrade() -> None:
    op.drop_column("rooms", "quiet_zone")

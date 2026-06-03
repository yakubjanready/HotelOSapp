"""housekeeping_tasks: overdue_warned flag (auto-warn past deadline)

Revision ID: 0014_overdue_warned
Revises: 0013_maintenance_photo
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0014_overdue_warned"
down_revision = "0013_maintenance_photo"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "housekeeping_tasks",
        sa.Column("overdue_warned", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("housekeeping_tasks", "overdue_warned")

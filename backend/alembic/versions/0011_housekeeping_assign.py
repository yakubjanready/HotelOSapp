"""housekeeping_tasks: auto-assign, timer, completion photo

Revision ID: 0011_housekeeping_assign
Revises: 0010_menu_attrs
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0011_housekeeping_assign"
down_revision = "0010_menu_attrs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "housekeeping_tasks", sa.Column("assigned_to_name", sa.String(length=120), nullable=True)
    )
    op.add_column(
        "housekeeping_tasks", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "housekeeping_tasks", sa.Column("deadline", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "housekeeping_tasks", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "housekeeping_tasks", sa.Column("photo_media_id", sa.String(length=64), nullable=True)
    )
    op.create_index(
        "ix_housekeeping_tasks_assigned_to", "housekeeping_tasks", ["assigned_to"]
    )


def downgrade() -> None:
    op.drop_index("ix_housekeeping_tasks_assigned_to", table_name="housekeeping_tasks")
    op.drop_column("housekeeping_tasks", "photo_media_id")
    op.drop_column("housekeeping_tasks", "completed_at")
    op.drop_column("housekeeping_tasks", "deadline")
    op.drop_column("housekeeping_tasks", "started_at")
    op.drop_column("housekeeping_tasks", "assigned_to_name")

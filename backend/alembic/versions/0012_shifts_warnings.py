"""admin: staff_shifts + staff_warnings

Revision ID: 0012_shifts_warnings
Revises: 0011_housekeeping_assign
Create Date: 2026-06-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_shifts_warnings"
down_revision = "0011_housekeeping_assign"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "staff_shifts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("staff_name", sa.String(length=120), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("clock_in", sa.DateTime(timezone=True), nullable=False),
        sa.Column("clock_out", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_staff_shifts_user_id", "staff_shifts", ["user_id"])
    op.create_index("ix_staff_shifts_created_at", "staff_shifts", ["created_at"])

    op.create_table(
        "staff_warnings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("staff_name", sa.String(length=120), nullable=False),
        sa.Column("issued_by", sa.String(length=64), nullable=False),
        sa.Column("issued_by_name", sa.String(length=120), nullable=False),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_staff_warnings_user_id", "staff_warnings", ["user_id"])
    op.create_index("ix_staff_warnings_created_at", "staff_warnings", ["created_at"])


def downgrade() -> None:
    op.drop_table("staff_warnings")
    op.drop_table("staff_shifts")

"""concierge_requests + notifications tables

Revision ID: 0004_concierge_notifications
Revises: 0003_payments
Create Date: 2026-06-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_concierge_notifications"
down_revision = "0003_payments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "concierge_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_no", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("details", sa.String(length=280), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="requested"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_concierge_requests_room_no", "concierge_requests", ["room_no"])
    op.create_index("ix_concierge_requests_kind", "concierge_requests", ["kind"])
    op.create_index("ix_concierge_requests_status", "concierge_requests", ["status"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("channel", sa.String(length=10), nullable=False),
        sa.Column("recipient", sa.String(length=160), nullable=False),
        sa.Column("subject", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("body", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("notifications")
    op.drop_table("concierge_requests")

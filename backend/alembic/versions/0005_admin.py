"""admin: audit_logs + settings tables

Revision ID: 0005_admin
Revises: 0004_concierge_notifications
Create Date: 2026-06-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_admin"
down_revision = "0004_concierge_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.String(length=64), nullable=True),
        sa.Column("user_role", sa.String(length=50), nullable=True),
        sa.Column("action", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=200), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    op.create_table(
        "settings",
        sa.Column("key", sa.String(length=60), primary_key=True),
        sa.Column("value", sa.String(length=300), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_table("settings")
    op.drop_table("audit_logs")

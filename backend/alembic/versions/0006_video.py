"""video_sessions table

Revision ID: 0006_video
Revises: 0005_admin
Create Date: 2026-06-03
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_video"
down_revision = "0005_admin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "video_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room", sa.String(length=120), nullable=False),
        sa.Column("caller", sa.String(length=120), nullable=False),
        sa.Column("target_role", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_video_sessions_room", "video_sessions", ["room"])
    op.create_index("ix_video_sessions_status", "video_sessions", ["status"])


def downgrade() -> None:
    op.drop_table("video_sessions")

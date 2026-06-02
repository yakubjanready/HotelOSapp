"""domain schema: rooms, guests, reservations, menu, orders, maintenance, housekeeping

Revision ID: 0002_domain
Revises: 0001_initial_auth
Create Date: 2026-06-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_domain"
down_revision = "0001_initial_auth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "room_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("base_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="2"),
        sa.UniqueConstraint("code", name="uq_room_types_code"),
    )
    op.create_index("ix_room_types_code", "room_types", ["code"])

    op.create_table(
        "rooms",
        sa.Column("room_no", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("room_type_code", sa.String(length=30), nullable=False),
        sa.Column("floor", sa.Integer(), nullable=False),
        sa.Column("near_elevator", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="clean"),
        sa.Column("last_cleaned_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["room_type_code"], ["room_types.code"]),
    )
    op.create_index("ix_rooms_room_type_code", "rooms", ["room_type_code"])
    op.create_index("ix_rooms_status", "rooms", ["status"])

    op.create_table(
        "guests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("document_id", sa.String(length=60), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "reservations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("guest_id", sa.Uuid(), nullable=False),
        sa.Column("room_no", sa.Integer(), nullable=False),
        sa.Column("check_in", sa.DateTime(timezone=True), nullable=False),
        sa.Column("check_out", sa.DateTime(timezone=True), nullable=True),
        sa.Column("nightly_rate", sa.Numeric(10, 2), nullable=False),
        sa.Column("discount_rate", sa.Numeric(5, 4), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="in_house"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["guest_id"], ["guests.id"]),
        sa.ForeignKeyConstraint(["room_no"], ["rooms.room_no"]),
    )
    op.create_index("ix_reservations_guest_id", "reservations", ["guest_id"])
    op.create_index("ix_reservations_room_no", "reservations", ["room_no"])
    op.create_index("ix_reservations_status", "reservations", ["status"])

    op.create_table(
        "charges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("reservation_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("description", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_charges_reservation_id", "charges", ["reservation_id"])

    op.create_table(
        "menu_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.UniqueConstraint("code", name="uq_menu_items_code"),
    )
    op.create_index("ix_menu_items_code", "menu_items", ["code"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="received"),
        sa.Column("total", sa.Numeric(10, 2), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_orders_room_no", "orders", ["room_no"])
    op.create_index("ix_orders_status", "orders", ["status"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("menu_code", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])

    op.create_table(
        "technicians",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("code", name="uq_technicians_code"),
    )
    op.create_index("ix_technicians_code", "technicians", ["code"])

    op.create_table(
        "maintenance_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_no", sa.Integer(), nullable=False),
        sa.Column("urgency", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("technician_code", sa.String(length=20), nullable=True),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_maintenance_requests_room_no", "maintenance_requests", ["room_no"])
    op.create_index("ix_maintenance_requests_status", "maintenance_requests", ["status"])

    op.create_table(
        "housekeeping_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("assigned_to", sa.String(length=60), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_housekeeping_tasks_room_no", "housekeeping_tasks", ["room_no"])


def downgrade() -> None:
    for table in (
        "housekeeping_tasks",
        "maintenance_requests",
        "technicians",
        "order_items",
        "orders",
        "menu_items",
        "charges",
        "reservations",
        "guests",
        "rooms",
        "room_types",
    ):
        op.drop_table(table)

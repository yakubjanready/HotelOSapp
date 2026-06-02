"""Shared domain data model for HotelOS (PostgreSQL).

Defines every operational table. Ownership is by convention: each service only
WRITES to the tables it owns and learns about others via broker events.

  reception     -> room_types, rooms, guests, reservations, charges
  room-service  -> menu_items, orders, order_items
  maintenance   -> technicians, maintenance_requests
  housekeeping  -> housekeeping_tasks
"""

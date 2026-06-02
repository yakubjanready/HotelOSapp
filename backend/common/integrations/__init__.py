"""External integration adapters for HotelOS.

Every integration is hidden behind a small interface with a **mock** fallback:
if the relevant key is absent from the environment, the mock implementation is
used (it logs / stores instead of calling the real service). This keeps
``docker compose up`` working with zero real credentials; flipping to the real
provider is just a matter of setting the key in ``.env``.
"""

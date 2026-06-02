"""API Gateway (BFF): the single browser entry point.

Verifies JWT access tokens, applies coarse authentication, and reverse-proxies
each request to the owning backend service. Fine-grained per-endpoint RBAC is
enforced inside the services themselves (defense in depth).
"""

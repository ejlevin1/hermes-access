"""aiohttp handlers of ``/access/v1``: parse -> ``AccessApiService`` -> JSON (lane plugin implements).

Order per request: body cap (413) -> portal token -> JWT (admin AUD for ``admin/...``) -> rate limits (429)
-> parse (422) -> service -> JSON. No CORS headers: the portal's backend is the only caller.
"""

from __future__ import annotations

from typing import Final

API_PREFIX: Final = "/access/v1"

ROUTES: Final[tuple[tuple[str, str], ...]] = (
    ("GET", "health"),
    ("GET", "me"),
    ("GET", "me/apps"),
    ("POST", "me/entra-groups"),
    ("GET", "admin/users"),
    ("GET", "admin/users/{email}"),
    ("GET", "admin/roles"),
    ("GET", "admin/groups"),
    ("GET", "admin/policies"),
    ("GET", "admin/apps"),
    ("GET", "admin/links"),
    ("GET", "admin/default-roles"),
    ("GET", "admin/audit"),
    ("POST", "admin/check"),
    ("POST", "admin/changes:preview"),
    ("POST", "admin/changes"),
    ("POST", "admin/sync/entra"),
)
"""``(method, path under API_PREFIX)`` of every route."""

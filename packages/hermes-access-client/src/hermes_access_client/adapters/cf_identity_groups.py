"""``CfIdentityGroupSource``: verified groups from Cloudflare Access identity (stub; client lane).

Semantics: fetch the identity for the Access token, read Entra group GUIDs, cache until ``exp``; any failure
is
``GroupLookup.unknown`` (never an exception into the app).
"""

from __future__ import annotations

from hermes_access_client.domain.decision import GroupLookup

_LANE = "client lane: CfIdentityGroupSource is not built yet"


class CfIdentityGroupSource:
    """``GroupSource`` over the Cloudflare Access identity endpoint of ``team_domain``."""

    def __init__(self, *, team_domain: str) -> None:
        raise NotImplementedError(_LANE)

    def groups_for(self, token: str, exp: float) -> GroupLookup:
        """Groups of the token's user."""
        raise NotImplementedError(_LANE)

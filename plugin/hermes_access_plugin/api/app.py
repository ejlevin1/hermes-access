"""``register_api``: composition root of the ``/access/v1`` API (lane plugin implements).

Called by ``registration.register_tools`` for every profile BEFORE the tools gate, inside its own try: a
failure logs one warning and the tools still register. Missing or disabled ``hermes-access-api.yaml``: no
routes, one log line.
"""

from __future__ import annotations

from ..runtime import Deps  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only


def register_api(ctx: object, deps: Deps) -> None:
    """Register the ``/access/v1`` routes on the gateway of ``ctx`` when the API is configured."""
    raise NotImplementedError("the access API is not implemented yet")

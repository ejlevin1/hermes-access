"""``python -m hermes_access_portal.healthcheck``: exit 0 when ``GET /healthz`` on 127.0.0.1:8080 is 200."""

from __future__ import annotations

import logging
from typing import Final

import httpx

logger = logging.getLogger(__name__)

HEALTH_URL: Final = "http://127.0.0.1:8080/healthz"
TIMEOUT_SECONDS: Final = 3.0
HTTP_OK: Final = 200


def probe(url: str = HEALTH_URL, *, transport: httpx.BaseTransport | None = None) -> int:
    """The exit code of one health probe of ``url`` (``transport`` lets tests answer without a socket)."""
    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT_SECONDS) as client:
            status = client.get(url).status_code
    except httpx.HTTPError as exc:
        logger.warning("healthcheck: %s", type(exc).__name__)
        return 1
    return 0 if status == HTTP_OK else 1


if __name__ == "__main__":
    raise SystemExit(probe())

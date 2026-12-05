"""``UrllibIdentityFetch``: the real ``IdentityFetch`` (stdlib ``urllib``; no redirects, bounded body)."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Mapping

from hermes_access_client.ports import IdentityFetchError

_OK = 200


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        return None


class UrllibIdentityFetch:
    """One GET with a hard timeout and body cap; redirects and non-200 answers are errors."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(_NoRedirect)

    def get(self, url: str, *, headers: Mapping[str, str], timeout_s: float, max_bytes: int) -> bytes:
        """The body, or ``IdentityFetchError`` (the message never carries request headers)."""
        request = urllib.request.Request(url, headers=dict(headers), method="GET")
        try:
            with self._opener.open(request, timeout=timeout_s) as response:
                status = int(response.status)
                body: bytes = response.read(max_bytes + 1)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise IdentityFetchError(f"request failed: {type(exc).__name__}") from exc
        if status != _OK:
            raise IdentityFetchError(f"unexpected status {status}")
        if len(body) > max_bytes:
            raise IdentityFetchError("response too large")
        return body

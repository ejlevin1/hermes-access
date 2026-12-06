"""``HttpsKeyFetcher``: the real ``KeyFetcher`` (stdlib ``urllib``: HTTPS only, no redirects, a timeout and a
body cap)."""

from __future__ import annotations

import urllib.request
from typing import Final
from urllib.error import HTTPError
from urllib.parse import urlsplit

TIMEOUT_S: Final = 5.0
MAX_BODY_BYTES: Final = 65536


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args: object, **_kwargs: object) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        """Refuse every redirect: ``urllib`` then raises the 3xx as an ``HTTPError``."""
        return


class HttpsKeyFetcher:
    """``KeyFetcher`` over HTTPS. Every failure (scheme, network, status, size) is an ``OSError``."""

    def __init__(
        self,
        *,
        timeout_s: float = TIMEOUT_S,
        max_bytes: int = MAX_BODY_BYTES,
        schemes: tuple[str, ...] = ("https",),
    ) -> None:
        self._timeout = timeout_s
        self._max = max_bytes
        self._schemes = schemes
        self._opener = urllib.request.build_opener(_NoRedirect())

    def fetch(self, url: str) -> bytes:
        """See ``KeyFetcher.fetch``."""
        if urlsplit(url).scheme not in self._schemes:
            raise OSError(f"refusing to fetch keys over {urlsplit(url).scheme or 'no scheme'}")
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with self._opener.open(request, timeout=self._timeout) as resp:
                body: bytes = resp.read(self._max + 1)
        except HTTPError as exc:
            raise OSError(f"key fetch answered HTTP {exc.code}") from exc
        if len(body) > self._max:
            raise OSError(f"key document larger than {self._max} bytes")
        return body

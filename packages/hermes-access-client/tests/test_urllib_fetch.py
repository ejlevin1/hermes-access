"""``UrllibIdentityFetch`` against a local HTTP server on ``127.0.0.1`` (no outside network)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from hermes_access_client.adapters.urllib_fetch import UrllibIdentityFetch
from hermes_access_client.ports import IdentityFetchError

pytestmark = pytest.mark.adapter


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif self.path == "/missing":
            self.send_response(404)
            self.end_headers()
        else:
            body = (self.headers.get("Cookie") or "").encode() if self.path == "/ok" else b"x" * 100
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def base() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _get(url: str, max_bytes: int = 1000) -> bytes:
    return UrllibIdentityFetch().get(url, headers={"Cookie": "k=v"}, timeout_s=5.0, max_bytes=max_bytes)


def test_returns_body_and_sends_headers(base: str) -> None:
    assert _get(base + "/ok") == b"k=v"


@pytest.mark.parametrize("path", ["/redirect", "/missing"])
def test_redirects_and_errors_raise(base: str, path: str) -> None:
    with pytest.raises(IdentityFetchError):
        _get(base + path)


def test_oversized_body_raises(base: str) -> None:
    with pytest.raises(IdentityFetchError, match="too large"):
        _get(base + "/big", max_bytes=50)


def test_connection_refused_raises() -> None:
    with pytest.raises(IdentityFetchError):
        _get("http://127.0.0.1:9/")

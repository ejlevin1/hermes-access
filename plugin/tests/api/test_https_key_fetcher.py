"""``HttpsKeyFetcher`` against a local HTTP server (HTTP allowed only for this test)."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from hermes_access_plugin.adapters.https_key_fetcher import HttpsKeyFetcher

BODY = b'{"keys": []}'


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/certs":
            self._send(200, BODY)
        elif self.path == "/big":
            self._send(200, b"x" * 2048)
        elif self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/certs")
            self.end_headers()
        else:
            self._send(404, b"")

    def _send(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def base() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_fetches_the_body(base: str) -> None:
    assert HttpsKeyFetcher(schemes=("http",)).fetch(f"{base}/certs") == BODY


def test_refuses_plain_http_by_default(base: str) -> None:
    with pytest.raises(OSError, match="refusing"):
        HttpsKeyFetcher().fetch(f"{base}/certs")


def test_does_not_follow_redirects(base: str) -> None:
    with pytest.raises(OSError, match="302"):
        HttpsKeyFetcher(schemes=("http",)).fetch(f"{base}/moved")


def test_error_status_is_an_oserror(base: str) -> None:
    with pytest.raises(OSError, match="404"):
        HttpsKeyFetcher(schemes=("http",)).fetch(f"{base}/nope")


def test_caps_the_body(base: str) -> None:
    with pytest.raises(OSError, match="larger than 1024"):
        HttpsKeyFetcher(schemes=("http",), max_bytes=1024).fetch(f"{base}/big")

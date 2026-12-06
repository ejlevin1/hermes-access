"""Request/response plumbing shared by the routers (no decisions: the services and the plugin decide)."""

from __future__ import annotations

from typing import Final

from fastapi import Request, Response
from pydantic import BaseModel

from hermes_access_portal.domain.records import GatewayReply, HttpMethod, ProxyRequest
from hermes_access_portal.domain.wire import PortalErrorBody, PortalErrorCode, PortalErrorDetail

JWT_HEADER: Final = "Cf-Access-Jwt-Assertion"
"""The header nginx passes from Cloudflare Access."""

SECURITY_HEADERS: Final = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}
"""Sent with every API reply and with ``index.html``."""


def secured(response: Response) -> Response:
    """``response`` with the security headers set."""
    response.headers.update(SECURITY_HEADERS)
    return response


def json_response(model: BaseModel) -> Response:
    """A wire model as a 200 JSON reply."""
    return secured(Response(content=model.model_dump_json(), media_type="application/json"))


def jwt_of(request: Request) -> str | None:
    """The caller's Cloudflare Access JWT, ``None`` when absent or blank."""
    value = request.headers.get(JWT_HEADER, "").strip()
    return value or None


async def proxy_request(request: Request, *, method: HttpMethod, plugin_path: str) -> ProxyRequest:
    """``request`` as a ``ProxyRequest`` for ``plugin_path`` (relative to ``/access/v1/``)."""
    body = await request.body() if method == "POST" else None
    return ProxyRequest(
        method=method,
        path=plugin_path,
        query=tuple(request.query_params.multi_items()),
        body=body,
        jwt=jwt_of(request),
    )


def reply_response(reply: GatewayReply) -> Response:
    """A reply as-is: status, raw body, content type."""
    return secured(Response(content=reply.body, status_code=reply.status, media_type=reply.content_type))


def error_response(status: int, code: PortalErrorCode, message: str) -> Response:
    """A BFF-originated ``PortalErrorBody`` reply."""
    body = PortalErrorBody(error=PortalErrorDetail(code=code, message=message))
    response = Response(content=body.model_dump_json(), status_code=status, media_type="application/json")
    return secured(response)

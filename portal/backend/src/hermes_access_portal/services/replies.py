"""BFF-originated error replies (the shape of the plugin's ``ErrorBody``)."""

from __future__ import annotations

from hermes_access_portal.domain.records import GatewayReply
from hermes_access_portal.domain.wire import PortalErrorBody, PortalErrorCode, PortalErrorDetail


def error_reply(status: int, code: PortalErrorCode, message: str) -> GatewayReply:
    """A ``PortalErrorBody`` as a reply."""
    body = PortalErrorBody(error=PortalErrorDetail(code=code, message=message))
    return GatewayReply(status=status, body=body.model_dump_json().encode("utf-8"))


def jwt_invalid_reply() -> GatewayReply:
    """401 for a request without a Cloudflare Access JWT (the plugin's own code ``jwt_invalid``)."""
    return GatewayReply(
        status=401,
        body=b'{"error":{"code":"jwt_invalid","message":"missing Cloudflare Access token"}}',
    )


def not_configured_reply() -> GatewayReply:
    """503 when the gateway URL or portal token is missing."""
    return error_reply(503, "not_configured", "the portal is not configured")


def unreachable_reply() -> GatewayReply:
    """502 when the plugin gateway does not answer."""
    return error_reply(502, "gateway_unreachable", "the Hermes gateway did not answer")

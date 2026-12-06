"""Portal errors raised by adapters through the ports and mapped to ``PortalErrorBody`` by the services."""

from __future__ import annotations


class PortalError(Exception):
    """Base of every portal error (messages never carry secrets or tokens)."""


class GatewayUnreachableError(PortalError):
    """The plugin gateway refused the connection or did not answer within the timeout."""


class GraphUnavailableError(PortalError):
    """Microsoft Graph (or the Entra token endpoint) failed or is not configured."""

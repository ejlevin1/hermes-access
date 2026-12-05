"""Read-only client for hermes-access: fast in-process RBAC/ABAC decisions for Hermes apps.

Entry point: ``from_config(app="example-app")`` -> ``AccessClient``.
"""

from importlib.metadata import PackageNotFoundError, version

from hermes_access_client.app import from_config
from hermes_access_client.domain.decision import Decision, Health, Request
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.services.access_client import AccessClient

try:
    __version__ = version("hermes-access-client")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = [
    "AccessClient",
    "ActionRef",
    "Decision",
    "EntityRef",
    "Health",
    "HermesAccessError",
    "Request",
    "__version__",
    "from_config",
]

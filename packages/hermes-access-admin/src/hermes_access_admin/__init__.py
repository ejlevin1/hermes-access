"""Admin services for hermes-access: store, validation, impact reports, snapshot publishing, audit."""

from importlib.metadata import PackageNotFoundError, version

from hermes_access_admin.domain.errors import AccessAdminError
from hermes_access_admin.services.api import AdminApi

try:
    __version__ = version("hermes-access-admin")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = ["AccessAdminError", "AdminApi", "__version__"]

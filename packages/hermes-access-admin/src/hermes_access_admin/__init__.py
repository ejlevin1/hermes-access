"""Admin services for hermes-access: store, validation, impact reports, snapshot publishing, audit."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("hermes-access-admin")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]

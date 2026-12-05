"""Read-only client for hermes-access: fast in-process RBAC/ABAC decisions for Hermes apps."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("hermes-access-client")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]

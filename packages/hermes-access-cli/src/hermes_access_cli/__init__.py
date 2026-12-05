"""The hermes-access command: manage and validate Hermes access control."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("hermes-access-cli")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]

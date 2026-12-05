"""Headless Hermes plugin for hermes-access (opt-in agent tools).

Stub created by the contract lane; the plugin lane owns the implementation. Hermes loads ``plugin/`` as a
directory and ``plugin/__init__.py`` imports this package relatively.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("hermes-access-plugin")
except PackageNotFoundError:  # pragma: no cover - source tree without install
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]

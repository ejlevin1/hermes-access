"""All 13 tools in registration order."""

from __future__ import annotations

from ..runtime import ToolSpec  # noqa: TID252 - Hermes loads plugin/ as a package: relative imports only
from .read import READ_TOOLS
from .write import WRITE_TOOLS

TOOLS: tuple[ToolSpec, ...] = READ_TOOLS + WRITE_TOOLS
TOOLSET = "hermes-access"

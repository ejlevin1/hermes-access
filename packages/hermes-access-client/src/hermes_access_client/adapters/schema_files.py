"""Writes the generated JSON Schemas to a directory (``uv run python -m
hermes_access_client.adapters.schema_files schemas``)."""

from __future__ import annotations

import sys
from pathlib import Path

from hermes_access_client.domain.json_schema import DOCUMENT_MODELS, render_json_schema


def write_json_schemas(directory: Path) -> tuple[Path, ...]:
    """Write every document schema into ``directory``; returns the paths written."""
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in DOCUMENT_MODELS:
        target = directory / name
        target.write_text(render_json_schema(name), encoding="utf-8")
        written.append(target)
    return tuple(written)


if __name__ == "__main__":  # pragma: no cover - maintainer entry point
    write_json_schemas(Path(sys.argv[1] if len(sys.argv) > 1 else "schemas"))

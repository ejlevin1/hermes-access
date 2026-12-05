"""Reads user-supplied input files (YAML or JSON documents and plain text)."""

from __future__ import annotations

from pathlib import Path

import yaml

from hermes_access_cli.domain.errors import InputError


def read_text(path: Path) -> str:
    """The text of ``path``; ``InputError`` when it cannot be read."""
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc.strerror}") from exc


def read_document(path: Path) -> object:
    """Decode a YAML or JSON file (JSON is YAML); ``InputError`` when unreadable or malformed."""
    try:
        return yaml.safe_load(read_text(path))
    except yaml.YAMLError as exc:
        raise InputError(f"{path} is not valid YAML or JSON: {exc}") from exc

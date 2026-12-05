"""Shared parse-edge helper: check a document's ``v`` before validating it against a versioned model."""

from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from hermes_access_client.domain.errors import HermesAccessError

M = TypeVar("M", bound=BaseModel)


def _version_of(raw: object) -> object:
    if isinstance(raw, dict):
        return raw.get("v")  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return None


def parse_versioned(
    raw: object, model: type[M], *, supported: int, error: type[HermesAccessError], what: str
) -> M:
    """Validate ``raw`` (decoded JSON/YAML) as ``model``.

    A ``v`` newer than ``supported`` raises ``error`` naming the version (the caller keeps its last good copy
    and fails closed); any other validation problem raises ``error`` with pydantic's message.
    """
    version = _version_of(raw)
    if isinstance(version, int) and not isinstance(version, bool) and version > supported:
        raise error(f"{what} v{version} is newer than supported v{supported}")
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise error(f"invalid {what}: {exc}") from exc


def parse_versioned_json(
    text: str | bytes, model: type[M], *, supported: int, error: type[HermesAccessError], what: str
) -> M:
    """Like ``parse_versioned`` for JSON text; malformed JSON raises ``error`` too."""
    try:
        raw: object = json.loads(text)
    except ValueError as exc:
        raise error(f"{what} is not valid JSON: {exc}") from exc
    return parse_versioned(raw, model, supported=supported, error=error, what=what)

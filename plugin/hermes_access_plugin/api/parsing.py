"""Request body and query parsing: JSON -> API models, with the op allow-list (422 ``op_not_allowed``)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import TypeVar

from hermes_access_client.domain.access_api import API_OP_TAGS, AuditQuery
from pydantic import BaseModel, ValidationError

from .errors import ApiError

M = TypeVar("M", bound=BaseModel)


def _check_ops(document: object) -> None:
    ops = document.get("ops") if isinstance(document, dict) else None  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
    if not isinstance(ops, list):
        return
    for op in ops:  # pyright: ignore[reportUnknownVariableType]
        tag = op.get("op") if isinstance(op, dict) else None  # pyright: ignore[reportUnknownVariableType, reportUnknownMemberType]
        if isinstance(tag, str) and tag not in API_OP_TAGS:
            raise ApiError(422, "op_not_allowed", f"operation {tag[:64]!r} is not allowed through the API")


def _invalid(exc: ValidationError) -> ApiError:
    first = exc.errors()[0] if exc.errors() else None
    where = ".".join(str(part) for part in first["loc"]) if first else ""
    what = first["msg"] if first else "invalid body"
    return ApiError(422, "validation", f"{where}: {what}" if where else what)


def parse_body(raw: bytes, model: type[M]) -> M:
    """Validate ``raw`` JSON as ``model``; ``ApiError`` 422 otherwise."""
    try:
        document: object = json.loads(raw)
    except ValueError as exc:
        raise ApiError(422, "validation", "body is not valid JSON") from exc
    _check_ops(document)
    try:
        return model.model_validate(document)
    except ValidationError as exc:
        raise _invalid(exc) from exc


def parse_audit_query(query: Mapping[str, str]) -> AuditQuery:
    """``since`` / ``who`` / ``limit`` of the audit route."""
    try:
        return AuditQuery.model_validate(dict(query))
    except ValidationError as exc:
        raise _invalid(exc) from exc

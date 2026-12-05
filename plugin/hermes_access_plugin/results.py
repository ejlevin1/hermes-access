"""Compact JSON envelope of every tool result: ``{"ok": true, "result": ...}`` or ``{"ok": false, "error":
...}``. Never a traceback."""

from __future__ import annotations

import json

from pydantic_core import to_jsonable_python


def ok_json(result: object) -> str:
    """Serialise a result (dataclasses, datetimes, sets) as compact JSON."""
    return json.dumps(
        {"ok": True, "result": to_jsonable_python(result, serialize_unknown=True)}, separators=(",", ":")
    )


def error_json(message: str) -> str:
    """Serialise an error message."""
    return json.dumps({"ok": False, "error": message}, separators=(",", ":"))

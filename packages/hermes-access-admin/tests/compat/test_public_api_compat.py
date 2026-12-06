"""Every public name of the published hermes-access-client 0.1.1 still exists with a compatible signature."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import TYPE_CHECKING

import hermes_access_client as ours
import pytest

if TYPE_CHECKING:
    from conftest import PublishedClient

pytestmark = pytest.mark.compat

PROBE = Path(__file__).with_name("probe_010.py")


def _params(obj: object) -> dict[str, bool]:
    try:
        sig = inspect.signature(obj)  # pyright: ignore[reportArgumentType]
    except (TypeError, ValueError):
        return {}
    return {
        name: p.default is inspect.Parameter.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
        for name, p in sig.parameters.items()
        if name not in ("self", "cls")
    }


def _compatible(path: str, old: dict[str, bool], new: dict[str, bool]) -> list[str]:
    """Problems: an old parameter is gone, or a parameter is required now that was not before."""
    problems = [f"{path}: parameter {n!r} was removed" for n in old if n not in new]
    problems += [
        f"{path}: parameter {n!r} became required" for n, req in new.items() if req and not old.get(n, False)
    ]
    return problems


@pytest.fixture(scope="module")
def published_api(published_client: PublishedClient) -> dict[str, dict[str, object]]:
    return json.loads(published_client.run(str(PROBE), "api"))


def test_every_published_name_is_still_exported(published_api: dict[str, dict[str, object]]) -> None:
    assert published_api
    assert set(published_api) <= set(ours.__all__)


def test_every_published_signature_is_compatible(published_api: dict[str, dict[str, object]]) -> None:
    problems: list[str] = []
    for name, entry in published_api.items():
        obj = getattr(ours, name)
        assert (entry["kind"] == "class") == inspect.isclass(obj), name
        if "params" in entry:
            problems += _compatible(name, entry["params"], _params(obj))  # pyright: ignore[reportArgumentType]
        methods: dict[str, dict[str, bool]] = entry.get("methods", {})  # pyright: ignore[reportAssignmentType]
        for method, old in methods.items():
            new_method = getattr(obj, method, None)
            if new_method is None:
                problems.append(f"{name}.{method} was removed")
                continue
            problems += _compatible(f"{name}.{method}", old, _params(new_method))
        fields: list[str] = entry.get("fields", [])  # pyright: ignore[reportAssignmentType]
        have = set(getattr(obj, "__dataclass_fields__", {}))
        problems += [f"{name}.{f} field was removed" for f in fields if f not in have]
    assert problems == []

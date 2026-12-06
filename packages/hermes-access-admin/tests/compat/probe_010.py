"""Probes run by the PUBLISHED hermes-access-client 0.1.1 (``python -I``); each prints one JSON document.

``api``                      public names of ``__all__`` with signatures (classes: public methods too)
``config <yaml> <json>``     parse the YAML config and the JSON dump of the other side's settings
``manifest <json>``          parse a manifest v1 document emitted by the code under test
"""

import inspect
import json
import sys
from pathlib import Path

import hermes_access_client as pkg
from hermes_access_client.adapters.yaml_config import YamlConfigSource
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.manifest import parse_manifest
from hermes_access_client.domain.settings import parse_settings


def _params(obj: object) -> dict[str, bool]:
    """Parameter name -> required, for a callable (``self``/``cls`` dropped)."""
    try:
        sig = inspect.signature(obj)  # pyright: ignore[reportArgumentType]
    except (TypeError, ValueError):
        return {}
    return {
        name: p.default is inspect.Parameter.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)
        for name, p in sig.parameters.items()
        if name not in ("self", "cls")
    }


def api() -> dict[str, object]:
    out: dict[str, object] = {}
    for name in pkg.__all__:
        obj = getattr(pkg, name)
        entry: dict[str, object] = {"kind": "class" if inspect.isclass(obj) else type(obj).__name__}
        if callable(obj):
            entry["params"] = _params(obj)
        if inspect.isclass(obj):
            entry["methods"] = {
                m: _params(f)
                for m, f in inspect.getmembers(obj, callable)
                if not m.startswith("_") and inspect.isfunction(f)
            }
            entry["fields"] = sorted(getattr(obj, "__dataclass_fields__", {}))
        out[name] = entry
    return out


def config(yaml_path: Path, other: Path) -> dict[str, object]:
    mine = YamlConfigSource(home=yaml_path.parent).load(yaml_path)
    theirs = parse_settings(json.loads(other.read_text()))
    return {"yaml": mine.model_dump(mode="json"), "other": theirs.model_dump(mode="json")}


def manifest(path: Path) -> dict[str, object]:
    parsed = parse_manifest(json.loads(path.read_text()))
    return {
        "app": parsed.app,
        "policies": [p.id for p in parsed.default_policies],
        "tests": len(parsed.tests),
    }


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "api":
        sys.stdout.write(json.dumps(api()) + "\n")
    elif cmd == "config":
        sys.stdout.write(json.dumps(config(Path(sys.argv[2]), Path(sys.argv[3]))) + "\n")
    elif cmd == "manifest":
        sys.stdout.write(json.dumps(manifest(Path(sys.argv[2]))) + "\n")
    elif cmd == "unknown-key":
        try:
            parse_settings({"v": 1, "api": {"enabled": True}})
        except HermesAccessError:
            sys.stdout.write(json.dumps({"rejected": True}) + "\n")
        else:
            sys.stdout.write(json.dumps({"rejected": False}) + "\n")


main()

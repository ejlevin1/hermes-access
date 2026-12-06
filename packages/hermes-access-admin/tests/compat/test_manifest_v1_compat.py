"""Manifest v1 fixtures still validate here, and the published client 0.1.1 parses what we emit."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hermes_access_admin.app import build_offline_validator
from hermes_access_client.domain.manifest import Manifest, parse_manifest
from hermes_access_client.domain.manifest_v2 import parse_any_manifest

if TYPE_CHECKING:
    from conftest import PublishedClient

pytestmark = pytest.mark.compat

REPO = Path(__file__).resolve().parents[4]
EXAMPLE = REPO / "examples" / "manifests" / "example-app.json"
PROBE = Path(__file__).with_name("probe_010.py")


def _raw() -> dict[str, object]:
    return json.loads(EXAMPLE.read_text())


def test_example_v1_manifest_parses_with_parse_manifest() -> None:
    manifest = parse_manifest(_raw())
    assert (manifest.app, manifest.namespace) == ("example-app", "ExampleApp")


def test_example_v1_manifest_parses_with_parse_any_manifest_as_v1() -> None:
    parsed = parse_any_manifest(_raw())
    assert isinstance(parsed, Manifest)
    assert parsed == parse_manifest(_raw())


def test_v1_manifest_without_v_field_is_still_v1() -> None:
    raw = _raw()
    raw.pop("v")
    assert isinstance(parse_any_manifest(raw), Manifest)


def test_example_v1_manifest_passes_the_offline_validator() -> None:
    report = build_offline_validator().manifest(parse_manifest(_raw()))
    assert [i for i in report.issues if i.severity == "error"] == []


def test_published_client_parses_the_v1_manifest_we_emit(
    published_client: PublishedClient, tmp_path: Path
) -> None:
    manifest = parse_manifest(_raw())
    emitted = tmp_path / "manifest.json"
    emitted.write_text(manifest.model_dump_json(by_alias=True))
    theirs = json.loads(published_client.run(str(PROBE), "manifest", str(emitted)))
    assert theirs == {
        "app": manifest.app,
        "policies": [p.id for p in manifest.default_policies],
        "tests": len(manifest.tests),
    }

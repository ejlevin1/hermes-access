from __future__ import annotations

from pathlib import Path

import pytest
from hermes_access_client.domain.errors import ConfigError, ManifestError, SnapshotError
from hermes_access_client.domain.manifest import parse_manifest
from hermes_access_client.domain.settings import FileLocation, RedisLocation, parse_settings
from hermes_access_client.domain.snapshot import parse_snapshot, parse_snapshot_json

POLICY: dict[str, object] = {"id": "p1", "text": "permit(principal, action, resource);"}
ENTITY: dict[str, object] = {
    "uid": {"type": "Hermes::Role", "id": "viewer"},
    "attrs": {"description": "x"},
    "parents": [],
}
SNAPSHOT: dict[str, object] = {
    "v": 1,
    "generation": 3,
    "published_at": "2026-01-01T00:00:00Z",
    "schema": "namespace Hermes {}",
    "policies": [POLICY],
    "entities": [ENTITY],
    "roles_index": {"alice@example.com": ["viewer"]},
    "group_roles": {"local:family": ["family"]},
    "apps": [{"name": "example-app", "namespace": "ExampleApp"}],
}
MANIFEST: dict[str, object] = {
    "v": 1,
    "app": "example-app",
    "namespace": "ExampleApp",
    "schema": "namespace ExampleApp {}",
    "default_policies": [],
    "tests": [
        {
            "name": "t",
            "principal": "alice@example.com",
            "action": 'ExampleApp::Action::"feature.use"',
            "resource": 'ExampleApp::Feature::"f"',
            "expect": "deny",
        }
    ],
}
FILE_LOC: dict[str, object] = {"kind": "file", "path": "x"}
SETTINGS: dict[str, object] = {
    "v": 1,
    "store": {"path": "store.sqlite"},
    "snapshot": {
        "sinks": [{"kind": "file", "path": "snapshot.json"}],
        "source": {"kind": "file", "path": "~/s.json"},
    },
}


def _with_extra(at: str) -> dict[str, object]:
    policy: dict[str, object] = dict(POLICY)
    entity: dict[str, object] = dict(ENTITY)
    raw: dict[str, object] = {**SNAPSHOT, "policies": [policy], "entities": [entity]}
    {"top": raw, "policy": policy, "entity": entity}[at]["surprise"] = True
    return raw


def test_snapshot_parses_with_schema_alias_and_round_trips() -> None:
    snap = parse_snapshot(SNAPSHOT)
    assert snap.schema_text == "namespace Hermes {}"
    assert snap.roles_index["alice@example.com"] == ("viewer",)
    assert "schema" in snap.model_dump(mode="json")
    assert parse_snapshot_json(snap.model_dump_json()) == snap


@pytest.mark.parametrize("extra_at", ["top", "policy", "entity"])
def test_snapshot_rejects_unknown_fields(extra_at: str) -> None:
    with pytest.raises(SnapshotError, match="invalid snapshot"):
        parse_snapshot(_with_extra(extra_at))


def test_snapshot_newer_version_is_a_snapshot_error() -> None:
    with pytest.raises(SnapshotError, match="v2 is newer"):
        parse_snapshot({**SNAPSHOT, "v": 2, "brand_new_field": 1})


def test_snapshot_older_or_bad_version_is_invalid() -> None:
    with pytest.raises(SnapshotError, match="invalid snapshot"):
        parse_snapshot({**SNAPSHOT, "v": 0})


def test_snapshot_bad_json_is_a_snapshot_error() -> None:
    with pytest.raises(SnapshotError, match="not valid JSON"):
        parse_snapshot_json("{")


def test_snapshot_requires_aware_published_at() -> None:
    with pytest.raises(SnapshotError):
        parse_snapshot({**SNAPSHOT, "published_at": "2026-01-01T00:00:00"})


def test_snapshot_is_frozen() -> None:
    snap = parse_snapshot(SNAPSHOT)
    with pytest.raises(ValueError, match="frozen"):
        snap.generation = 4  # pyright: ignore[reportAttributeAccessIssue]


def test_manifest_parses_and_forbids_extra() -> None:
    manifest = parse_manifest(MANIFEST)
    assert manifest.namespace == "ExampleApp"
    assert manifest.tests[0].groups == ()
    with pytest.raises(ManifestError):
        parse_manifest({**MANIFEST, "extra": 1})
    with pytest.raises(ManifestError, match="v3 is newer"):
        parse_manifest({**MANIFEST, "v": 3})


def test_settings_defaults_and_kinds() -> None:
    settings = parse_settings(SETTINGS)
    assert isinstance(settings.snapshot.source, FileLocation)
    assert settings.audit.log_denials == "sample"
    assert settings.tools.profiles == ()
    redis_source = {"kind": "redis", "url_env": "HAC_REDIS_URL"}
    redis = parse_settings({**SETTINGS, "snapshot": {"sinks": [FILE_LOC], "source": redis_source}})
    assert isinstance(redis.snapshot.source, RedisLocation)


@pytest.mark.parametrize(
    "bad",
    [
        {**SETTINGS, "extra": 1},
        {**SETTINGS, "v": 2},
        {**SETTINGS, "snapshot": {"sinks": [], "source": FILE_LOC}},
        {**SETTINGS, "snapshot": {"sinks": [{"kind": "s3", "path": "x"}], "source": FILE_LOC}},
        {**SETTINGS, "snapshot": {"sinks": [{"kind": "redis", "url_env": "lower"}], "source": FILE_LOC}},
        {
            **SETTINGS,
            "snapshot": {"sinks": [{"kind": "redis", "url_env": "U", "url": "x"}], "source": FILE_LOC},
        },
        {**SETTINGS, "audit": {"log_denials": "some"}},
    ],
)
def test_settings_rejects_invalid(bad: dict[str, object]) -> None:
    with pytest.raises(ConfigError):
        parse_settings(bad)


def test_settings_resolved_expands_tilde_and_relative_paths() -> None:
    settings = parse_settings(SETTINGS).resolved(base_dir=Path("/cfg"), home=Path("/home/u"))
    assert settings.store.path == Path("/cfg/store.sqlite")
    assert settings.snapshot.sinks[0] == FileLocation(path=Path("/cfg/snapshot.json"))
    assert settings.snapshot.source == FileLocation(path=Path("/home/u/s.json"))
    assert settings.inventory.hermes_home == Path("/home/u/.hermes")

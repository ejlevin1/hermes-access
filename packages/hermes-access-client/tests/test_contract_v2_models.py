"""Contract of this build's client models: ManifestV2, the /access/v1 bodies, ApiSettings; v1 untouched."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest
from hermes_access_client.domain.access_api import (
    API_MODELS,
    API_OP_TAGS,
    ChangesRequest,
    ErrorBody,
    HealthResponse,
    MeResponse,
)
from hermes_access_client.domain.api_settings import (
    API_CONFIG_ENV,
    ApiSettings,
    api_settings_path,
    parse_api_settings,
)
from hermes_access_client.domain.errors import ConfigError, ManifestError
from hermes_access_client.domain.manifest import Manifest, parse_manifest
from hermes_access_client.domain.manifest_v2 import ManifestV2, manifest_v1_view, parse_any_manifest
from hermes_access_client.domain.snapshot import Snapshot
from pydantic import TypeAdapter, ValidationError

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"
V1_MANIFEST: dict[str, Any] = {
    "v": 1,
    "app": "example-app",
    "namespace": "ExampleApp",
    "schema": "namespace ExampleApp {}",
}
V2_MANIFEST: dict[str, Any] = {
    **V1_MANIFEST,
    "v": 2,
    "roles": [{"id": "example-user", "description": "Uses ExampleApp", "parents": []}],
    "launcher": {"title": "ExampleApp", "url": "https://example.com/app", "roles": ["example-user"]},
}
CF = {"team_domain": "https://team.example.com", "portal_aud": "a" * 64, "admin_aud": "b" * 64}
V1_SCHEMA_SHA256 = {
    "snapshot-v1.schema.json": "3bb437bec48d7f5d2291d1fc43723fcf9c08d853deaa0452c37fb62c4e0efa46",
    "manifest-v1.schema.json": "945f5a7b864d36f0e9eafa8f89a3853afe71815dc2d8e70ec0cebd5f42c62e7e",
}


def test_v1_manifest_json_still_parses_with_parse_manifest() -> None:
    manifest = parse_manifest(V1_MANIFEST)
    assert isinstance(manifest, Manifest)
    assert manifest.v == 1
    with pytest.raises(ManifestError, match="v2 is newer than supported v1"):
        parse_manifest(V2_MANIFEST)


def test_parse_any_manifest_reads_v1_and_v2() -> None:
    assert isinstance(parse_any_manifest(V1_MANIFEST), Manifest)
    assert isinstance(parse_any_manifest({k: v for k, v in V1_MANIFEST.items() if k != "v"}), Manifest)
    v2 = parse_any_manifest(V2_MANIFEST)
    assert isinstance(v2, ManifestV2)
    assert v2.roles[0].id == "example-user"
    assert v2.launcher is not None
    assert v2.launcher.roles == ("example-user",)


def test_parse_any_manifest_refuses_newer_and_unknown_fields() -> None:
    with pytest.raises(ManifestError, match="v3 is newer than supported v2"):
        parse_any_manifest({**V2_MANIFEST, "v": 3})
    with pytest.raises(ManifestError):
        parse_any_manifest({**V2_MANIFEST, "extra": True})
    with pytest.raises(ManifestError):
        parse_any_manifest({**V2_MANIFEST, "launcher": {"title": "x", "url": "javascript:alert(1)"}})


def test_manifest_v1_view_keeps_the_v1_fields() -> None:
    v2 = ManifestV2.model_validate(V2_MANIFEST)
    assert manifest_v1_view(v2) == parse_manifest(V1_MANIFEST)
    v1 = parse_manifest(V1_MANIFEST)
    assert manifest_v1_view(v1) is v1


def test_snapshot_model_is_unchanged() -> None:
    assert set(Snapshot.model_fields) == {
        "v",
        "generation",
        "published_at",
        "schema_text",
        "policies",
        "entities",
        "roles_index",
        "group_roles",
        "apps",
    }
    assert Snapshot.model_fields["v"].default == 1
    assert Snapshot.model_config.get("extra") == "forbid"


@pytest.mark.parametrize("name", sorted(V1_SCHEMA_SHA256))
def test_v1_schema_files_are_byte_identical_to_main(name: str) -> None:
    digest = hashlib.sha256((SCHEMAS_DIR / name).read_bytes()).hexdigest()
    assert digest == V1_SCHEMA_SHA256[name]


@pytest.mark.parametrize("model", API_MODELS, ids=lambda m: m.__name__)
def test_api_models_forbid_unknown_fields(model: type[Any]) -> None:
    assert model.model_config.get("extra") == "forbid"


def test_api_bodies_validate_and_reject_extras() -> None:
    health = HealthResponse(version="0.1.1", configured=False)
    assert health.model_dump() == {"status": "ok", "api": "v1", "version": "0.1.1", "configured": False}
    me = MeResponse.model_validate({"email": "alice@example.com", "state": "active"})
    assert me.provisioned is False
    with pytest.raises(ValidationError):
        MeResponse.model_validate({"email": "alice@example.com", "state": "active", "admin": True})
    error = ErrorBody.model_validate({"error": {"code": "rate_limited", "message": "slow down"}})
    assert error.error.code == "rate_limited"


def test_changes_request_needs_ops_reason_and_generation() -> None:
    op = {"op": "set_default_roles", "roles": ["family"]}
    ok = ChangesRequest.model_validate({"ops": [op], "reason": "onboarding", "expected_generation": 4})
    assert ok.ops[0].op == "set_default_roles"
    bads: tuple[dict[str, object], ...] = (
        {"ops": [op], "reason": " ", "expected_generation": 4},
        {"ops": [], "reason": "x", "expected_generation": 4},
        {"ops": [op], "reason": "x"},
        {"ops": [{"op": "register_app", "manifest": V1_MANIFEST}], "reason": "x", "expected_generation": 1},
        {
            "ops": [{"op": "provision_user", "email": "bob@example.com", "state": "active"}],
            "reason": "x",
            "expected_generation": 1,
        },
    )
    for bad in bads:
        with pytest.raises(ValidationError):
            ChangesRequest.model_validate(bad)


def test_api_op_tags_match_the_op_union() -> None:
    adapter = TypeAdapter(ChangesRequest)
    schema = adapter.json_schema()
    tags = {
        d["properties"]["op"]["const"] for d in schema["$defs"].values() if "op" in d.get("properties", {})
    }
    assert tags == set(API_OP_TAGS)


def test_api_settings_defaults_and_validation() -> None:
    assert parse_api_settings({"v": 1}) == ApiSettings()
    enabled = parse_api_settings({"v": 1, "enabled": True, "cf_access": CF})
    assert enabled.token_env == "HERMES_ACCESS_PORTAL_TOKEN"
    assert enabled.cf_access is not None
    assert enabled.cf_access.jwks_ttl_seconds == 3600
    assert (enabled.limits.max_body_bytes, enabled.limits.per_user_per_minute) == (65536, 60)
    assert enabled.limits.failed_auth_per_minute == 20
    for bad in ({"v": 1, "enabled": True}, {"v": 1, "surprise": 1}, {"v": 2}):
        with pytest.raises(ConfigError):
            parse_api_settings(bad)


def test_api_settings_path_prefers_the_env_then_the_access_config_dir() -> None:
    config = Path("/srv/hermes/hermes-access.yaml")
    assert api_settings_path({}, config) == Path("/srv/hermes/hermes-access-api.yaml")
    assert api_settings_path({API_CONFIG_ENV: "/etc/api.yaml"}, config) == Path("/etc/api.yaml")
    assert api_settings_path({API_CONFIG_ENV: "  "}, config) == Path("/srv/hermes/hermes-access-api.yaml")

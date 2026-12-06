from __future__ import annotations

import json
from pathlib import Path

import pytest
from hermes_access_client.adapters.schema_files import write_json_schemas
from hermes_access_client.domain.access_api import API_MODELS
from hermes_access_client.domain.json_schema import DOCUMENT_MODELS, SCHEMA_FILES, render_json_schema

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"
REGEN = "uv run python -m hermes_access_client.adapters.schema_files schemas"


@pytest.mark.parametrize("name", sorted(SCHEMA_FILES))
def test_committed_json_schema_matches_model(name: str) -> None:
    committed = (SCHEMAS_DIR / name).read_text(encoding="utf-8")
    assert committed == render_json_schema(name), f"schemas/{name} drifted from the model; run: {REGEN}"


@pytest.mark.adapter
def test_schema_files_writer(tmp_path: Path) -> None:
    written = write_json_schemas(tmp_path)
    assert {p.name for p in written} == set(DOCUMENT_MODELS)
    assert all(p.read_text(encoding="utf-8") == render_json_schema(p.name) for p in written)


def test_snapshot_schema_forbids_additional_properties_and_uses_alias() -> None:
    text = render_json_schema("snapshot-v1.schema.json")
    assert '"additionalProperties": false' in text
    assert '"schema"' in text
    assert "schema_text" not in text


def test_access_api_schema_is_one_document_with_a_def_per_model() -> None:
    document = json.loads(render_json_schema("access-api-v1.schema.json"))
    assert document["$id"].endswith("schemas/access-api-v1.schema.json")
    assert {m.__name__ for m in API_MODELS} <= set(document["$defs"])
    assert all(
        d.get("additionalProperties") is False for d in document["$defs"].values() if "properties" in d
    )


def test_manifest_v2_schema_is_generated() -> None:
    assert "manifest-v2.schema.json" in DOCUMENT_MODELS
    assert '"launcher"' in render_json_schema("manifest-v2.schema.json")

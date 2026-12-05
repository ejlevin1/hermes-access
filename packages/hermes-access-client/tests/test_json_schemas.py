from __future__ import annotations

from pathlib import Path

import pytest
from hermes_access_client.adapters.schema_files import write_json_schemas
from hermes_access_client.domain.json_schema import DOCUMENT_MODELS, render_json_schema

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"
REGEN = "uv run python -m hermes_access_client.adapters.schema_files schemas"


@pytest.mark.parametrize("name", sorted(DOCUMENT_MODELS))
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

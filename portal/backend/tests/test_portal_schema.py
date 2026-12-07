from __future__ import annotations

import json
from pathlib import Path

from hermes_access_portal.domain.wire import PORTAL_WIRE_MODELS
from hermes_access_portal.domain.wire_schema import SCHEMA_FILE_NAME, render_bff_schema

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schema" / SCHEMA_FILE_NAME
WIRE_NAMES = {
    "PortalAppsResponse",
    "PortalSessionInfo",
    "PortalSyncRequest",
    "PortalSyncResult",
    "PortalSyncStatus",
    "PortalHealth",
    "PortalErrorBody",
}


def test_portal_bff_schema_file_matches_the_models() -> None:
    regen = "uv run python -m hermes_access_portal.schema > portal/backend/schema/portal-bff-v1.schema.json"
    assert SCHEMA_PATH.read_text(encoding="utf-8") == render_bff_schema(), f"schema drift: run `{regen}`"


def test_portal_bff_schema_holds_every_wire_model() -> None:
    defs = json.loads(render_bff_schema())["$defs"]

    assert {model.__name__ for model in PORTAL_WIRE_MODELS} == WIRE_NAMES
    assert WIRE_NAMES | {"AppLinkBody", "PortalErrorDetail", "SyncIssue"} == set(defs)


def test_portal_bff_schema_is_stable() -> None:
    assert render_bff_schema() == render_bff_schema()


def test_portal_wire_models_forbid_extra_fields() -> None:
    for model in PORTAL_WIRE_MODELS:
        assert model.model_config.get("extra") == "forbid", model.__name__
        assert model.model_config.get("frozen") is True, model.__name__

"""The JSON Schema document of the BFF wire models (``schema/portal-bff-v1.schema.json``)."""

from __future__ import annotations

import json
from typing import Final

from pydantic.json_schema import models_json_schema

from hermes_access_portal.domain.wire import PORTAL_WIRE_MODELS

SCHEMA_FILE_NAME: Final = "portal-bff-v1.schema.json"
SCHEMA_ID: Final = (
    "https://github.com/ejlevin1/hermes-access/blob/main/portal/backend/schema/" + SCHEMA_FILE_NAME
)
JSON_SCHEMA_DIALECT: Final = "https://json-schema.org/draft/2020-12/schema"


def render_bff_schema() -> str:
    """Every BFF wire model in ``$defs``; stable (sorted keys) and newline-terminated."""
    _, schema = models_json_schema(
        [(model, "validation") for model in PORTAL_WIRE_MODELS],
        by_alias=True,
        title=SCHEMA_FILE_NAME.removesuffix(".schema.json"),
    )
    document: dict[str, object] = {"$schema": JSON_SCHEMA_DIALECT, "$id": SCHEMA_ID}
    document.update(schema)
    return json.dumps(document, indent=2, sort_keys=True) + "\n"

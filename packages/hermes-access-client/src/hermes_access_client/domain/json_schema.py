"""JSON Schemas of the published document formats, generated from the models (``schemas/*.schema.json``)."""

from __future__ import annotations

import json
from typing import Final

from pydantic import BaseModel

from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.snapshot import Snapshot

SCHEMA_BASE_URL: Final = "https://github.com/ejlevin1/hermes-access/blob/main/schemas/"

DOCUMENT_MODELS: Final[dict[str, type[BaseModel]]] = {
    "snapshot-v1.schema.json": Snapshot,
    "manifest-v1.schema.json": Manifest,
}
"""File name -> model; the drift test keeps ``schemas/`` equal to ``render_json_schema`` of each."""


def render_json_schema(file_name: str) -> str:
    """The JSON Schema text for ``file_name`` (a key of ``DOCUMENT_MODELS``), stable and
    newline-terminated."""
    schema = DOCUMENT_MODELS[file_name].model_json_schema(by_alias=True, mode="validation")
    document = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": SCHEMA_BASE_URL + file_name}
    document.update(schema)
    return json.dumps(document, indent=2, sort_keys=True) + "\n"

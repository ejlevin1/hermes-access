"""JSON Schemas of the published document formats, generated from the models (``schemas/*.schema.json``)."""

from __future__ import annotations

import json
from typing import Final

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from hermes_access_client.domain.access_api import API_MODELS
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.manifest_v2 import ManifestV2
from hermes_access_client.domain.snapshot import Snapshot

SCHEMA_BASE_URL: Final = "https://github.com/ejlevin1/hermes-access/blob/main/schemas/"
JSON_SCHEMA_DIALECT: Final = "https://json-schema.org/draft/2020-12/schema"

DOCUMENT_MODELS: Final[dict[str, type[BaseModel]]] = {
    "snapshot-v1.schema.json": Snapshot,
    "manifest-v1.schema.json": Manifest,
    "manifest-v2.schema.json": ManifestV2,
}
"""File name -> model; the drift test keeps ``schemas/`` equal to ``render_json_schema`` of each."""

API_DOCUMENTS: Final[dict[str, tuple[type[BaseModel], ...]]] = {
    "access-api-v1.schema.json": API_MODELS,
}
"""File name -> the models of one multi-model document (one ``$defs`` entry per model)."""

SCHEMA_FILES: Final[tuple[str, ...]] = (*DOCUMENT_MODELS, *API_DOCUMENTS)
"""Every generated schema file under ``schemas/``."""


def _header(file_name: str) -> dict[str, object]:
    return {"$schema": JSON_SCHEMA_DIALECT, "$id": SCHEMA_BASE_URL + file_name}


def _render_api_document(file_name: str) -> dict[str, object]:
    models = API_DOCUMENTS[file_name]
    _, schema = models_json_schema(
        [(model, "validation") for model in models],
        by_alias=True,
        title=file_name.removesuffix(".schema.json"),
    )
    document = _header(file_name)
    document.update(schema)
    return document


def render_json_schema(file_name: str) -> str:
    """The JSON Schema text for ``file_name`` (a name of ``SCHEMA_FILES``), stable and newline-terminated."""
    if file_name in API_DOCUMENTS:
        document = _render_api_document(file_name)
    else:
        schema = DOCUMENT_MODELS[file_name].model_json_schema(by_alias=True, mode="validation")
        document = _header(file_name)
        document.update(schema)
    return json.dumps(document, indent=2, sort_keys=True) + "\n"

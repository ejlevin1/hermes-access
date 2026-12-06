"""Manifest v2 (additive): v1's fields plus the roles an app declares and its launcher link.

``Manifest``/``parse_manifest`` (v1) are unchanged; readers that accept both call ``parse_any_manifest``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from hermes_access_client.domain.errors import ManifestError
from hermes_access_client.domain.manifest import MANIFEST_VERSION, Manifest, PolicyTestCase, parse_manifest
from hermes_access_client.domain.snapshot import PolicyText
from hermes_access_client.domain.versioned import parse_versioned

MANIFEST_V2_VERSION = 2
ROLE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"
LINK_URL_PATTERN = r"^(https?://|/)\S*$"

_STRICT = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, serialize_by_alias=True)


class RoleDecl(BaseModel):
    """A role the app needs: created (owned by ``app:<name>``) when the manifest is registered."""

    model_config = _STRICT

    id: str = Field(pattern=ROLE_ID_PATTERN)
    description: str = ""
    parents: tuple[str, ...] = ()


class LauncherDecl(BaseModel):
    """The app's landing link, shown to users holding any of ``roles`` (none = every active user)."""

    model_config = _STRICT

    title: str = Field(min_length=1)
    url: str = Field(pattern=LINK_URL_PATTERN)
    icon: str | None = None
    description: str = ""
    roles: tuple[str, ...] = ()


class ManifestV2(BaseModel):
    """Manifest v2 (``extra="forbid"``): the v1 fields, ``roles`` and an optional ``launcher``."""

    model_config = _STRICT

    v: Literal[2] = 2
    app: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    namespace: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    schema_text: str = Field(alias="schema")
    default_policies: tuple[PolicyText, ...] = ()
    tests: tuple[PolicyTestCase, ...] = ()
    roles: tuple[RoleDecl, ...] = ()
    launcher: LauncherDecl | None = None


def _version_of(raw: object) -> object:
    if isinstance(raw, dict):
        return raw.get("v", MANIFEST_VERSION)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return MANIFEST_VERSION


def parse_any_manifest(raw: object) -> Manifest | ManifestV2:
    """Validate decoded YAML/JSON as Manifest v1 (``v`` 1 or absent) or v2; anything newer or invalid raises
    ``ManifestError``."""
    if _version_of(raw) == MANIFEST_VERSION:
        return parse_manifest(raw)
    return parse_versioned(
        raw, ManifestV2, supported=MANIFEST_V2_VERSION, error=ManifestError, what="manifest"
    )


def manifest_v1_view(manifest: Manifest | ManifestV2) -> Manifest:
    """The v1 part of ``manifest`` (``manifest`` itself when it is v1), for code that validates the schema
    fragment, default policies and tests."""
    if isinstance(manifest, Manifest):
        return manifest
    return Manifest(
        app=manifest.app,
        namespace=manifest.namespace,
        schema=manifest.schema_text,
        default_policies=manifest.default_policies,
        tests=manifest.tests,
    )

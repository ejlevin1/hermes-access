"""Manifest v1: what an app registers (its Cedar namespace fragment, default policies and policy tests)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from hermes_access_client.domain.errors import ManifestError
from hermes_access_client.domain.snapshot import PolicyText
from hermes_access_client.domain.versioned import parse_versioned

MANIFEST_VERSION = 1

_STRICT = ConfigDict(frozen=True, extra="forbid", populate_by_name=True, serialize_by_alias=True)


class PolicyTestCase(BaseModel):
    """A policy test: ``principal`` is an email, ``action``/``resource`` Cedar uids
    (``ExampleApp::Action::"feature.use"``); ``groups`` None means UNKNOWN."""

    model_config = _STRICT

    name: str = Field(min_length=1)
    principal: str = Field(min_length=1)
    groups: tuple[str, ...] | None = ()
    action: str
    resource: str
    context: dict[str, str] = Field(default_factory=dict[str, str])
    expect: Literal["allow", "deny"]


class Manifest(BaseModel):
    """Manifest v1 (``extra="forbid"``): ``schema`` is a Cedar fragment declaring only ``namespace``."""

    model_config = _STRICT

    v: Literal[1] = 1
    app: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    namespace: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    schema_text: str = Field(alias="schema")
    default_policies: tuple[PolicyText, ...] = ()
    tests: tuple[PolicyTestCase, ...] = ()


def parse_manifest(raw: object) -> Manifest:
    """Validate decoded YAML/JSON as Manifest v1; newer ``v`` or invalid fields raise ``ManifestError``."""
    return parse_versioned(raw, Manifest, supported=MANIFEST_VERSION, error=ManifestError, what="manifest")

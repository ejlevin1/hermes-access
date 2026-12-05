"""Offline validation, no store needed (stub; admin lane).

Semantics: ``validate_manifest`` checks the fragment declares only its namespace, parses merged with the
bundled
``Hermes::`` schema (and ``registered`` manifests), default policies type-check and mention only ``Hermes::``
and the app's namespace, test names are unique and test uids parse. ``engine`` defaults to the client's
``default_engine()``.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.snapshot import PolicyText
from hermes_access_client.ports import PolicyEngine

from hermes_access_admin.domain.reports import ValidationReport

_LANE = "admin lane"


def validate_manifest(
    manifest: Manifest, registered: Sequence[Manifest] = (), *, engine: PolicyEngine | None = None
) -> ValidationReport:
    """Validate an app manifest against the Hermes schema and the already ``registered`` manifests."""
    raise NotImplementedError(_LANE)


def validate_policies(
    policies: Sequence[PolicyText], schema: str, *, engine: PolicyEngine | None = None
) -> ValidationReport:
    """Type-check policies against a (merged) schema; one issue per problem."""
    raise NotImplementedError(_LANE)


def validate_snapshot(path: Path, *, engine: PolicyEngine | None = None) -> ValidationReport:
    """Parse a snapshot file as v1 and compile it (schema, policies, entities)."""
    raise NotImplementedError(_LANE)

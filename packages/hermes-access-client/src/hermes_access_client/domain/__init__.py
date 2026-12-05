"""Client domain: ids, refs, hot-path request/decision types, Snapshot/Manifest/Settings v1, errors,
schema."""

from hermes_access_client.domain.decision import REASON_GROUPS_UNKNOWN, Decision, GroupLookup, Health, Request
from hermes_access_client.domain.engine import CompiledPolicies
from hermes_access_client.domain.errors import (
    ConfigError,
    ForbiddenEntityError,
    HermesAccessError,
    ManifestError,
    PolicyCompileError,
    SnapshotError,
)
from hermes_access_client.domain.manifest import Manifest, PolicyTestCase, parse_manifest
from hermes_access_client.domain.refs import ActionRef, CedarValue, Entity, EntityRef
from hermes_access_client.domain.settings import AccessSettings, parse_settings
from hermes_access_client.domain.snapshot import (
    AppInfo,
    CedarEntity,
    EntityUid,
    LoadedSnapshot,
    PolicyText,
    Snapshot,
    parse_snapshot,
    parse_snapshot_json,
)

__all__ = [
    "REASON_GROUPS_UNKNOWN",
    "AccessSettings",
    "ActionRef",
    "AppInfo",
    "CedarEntity",
    "CedarValue",
    "CompiledPolicies",
    "ConfigError",
    "Decision",
    "Entity",
    "EntityRef",
    "EntityUid",
    "ForbiddenEntityError",
    "GroupLookup",
    "Health",
    "HermesAccessError",
    "LoadedSnapshot",
    "Manifest",
    "ManifestError",
    "PolicyCompileError",
    "PolicyTestCase",
    "PolicyText",
    "Request",
    "Snapshot",
    "SnapshotError",
    "parse_manifest",
    "parse_settings",
    "parse_snapshot",
    "parse_snapshot_json",
]

"""A snapshot published by this code decides the same in the PUBLISHED hermes-access-client 0.1.1."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.domain.changes import (
    Actor,
    AssignMembership,
    ChangeSet,
    GrantPolicy,
    RegisterApp,
    SetDefaultRoles,
    SetUserState,
    SyncEntraGroups,
    UpsertEntity,
    UpsertLink,
)
from hermes_access_admin.domain.records import EntraGroup, LinkRecord
from hermes_access_admin.services.admin_service import AdminService
from hermes_access_client.adapters.cedar_engine import CedarEngine
from hermes_access_client.app import from_config
from hermes_access_client.domain.decision import Request
from hermes_access_client.domain.manifest_v2 import LauncherDecl, ManifestV2, RoleDecl
from hermes_access_client.domain.refs import ActionRef, EntityRef
from hermes_access_client.domain.settings import parse_settings

if TYPE_CHECKING:
    from conftest import PublishedClient

pytestmark = pytest.mark.compat

ADMIN = Actor(kind="cli", name="alice@example.com")
PORTAL = Actor(kind="web", name="alice@example.com", via="portal")
FAMILY = EntityRef("Hermes::Role", "family")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
HOUSEHOLD = EntityRef("Hermes::Profile", "household")
ENTRA_GROUP = "00000000-0000-0000-0000-00000000aaaa"
OTHER_GROUP = "00000000-0000-0000-0000-00000000bbbb"
APP_SCHEMA = (
    "namespace ExampleApp {\n"
    '  action "feature.use" appliesTo { principal: [Hermes::User], resource: [Hermes::Profile],'
    " context: Hermes::Context };\n}\n"
)
APP_POLICY = (
    'permit(principal in Hermes::Role::"example-editor", action == ExampleApp::Action::"feature.use", '
    "resource is Hermes::Profile);"
)


class _Clock:
    def now(self) -> float:
        return 1_767_225_600.0


def _manifest_v2() -> ManifestV2:
    return ManifestV2(
        app="example-app",
        namespace="ExampleApp",
        schema=APP_SCHEMA,
        default_policies=({"id": "example-editor-feature", "text": APP_POLICY},),  # pyright: ignore[reportArgumentType]
        roles=(RoleDecl(id="example-editor", description="edits", parents=("family",)),),
        launcher=LauncherDecl(title="ExampleApp", url="https://example.com/app", roles=("example-editor",)),
    )


@pytest.fixture
def published(tmp_path: Path) -> Path:
    """Publish a rich v2 store (users incl. a disabled one, Entra groups, Default roles, links, grants, a
    v2 app) and return the config file path both clients read."""
    snapshot = tmp_path / "out" / "snapshot.json"
    config = tmp_path / "access.yaml"
    config.write_text(
        "v: 1\n"
        f"store:\n  path: {tmp_path / 'store.sqlite'}\n"
        f"snapshot:\n  sinks:\n    - kind: file\n      path: {snapshot}\n"
        f"  source:\n    kind: file\n    path: {snapshot}\n"
        f"inventory:\n  hermes_home: {tmp_path / 'hermes'}\n"
    )
    settings = parse_settings(
        {
            "store": {"path": str(tmp_path / "store.sqlite")},
            "snapshot": {
                "sinks": [{"kind": "file", "path": str(snapshot)}],
                "source": {"kind": "file", "path": str(snapshot)},
            },
            "inventory": {"hermes_home": str(tmp_path / "hermes")},
        }
    )
    service = AdminService(
        repository=SqliteAccessRepository(settings.store.path),
        sinks=(FileSnapshotSink(snapshot),),
        inventory=FsHermesInventory(tmp_path / "hermes"),
        engine=CedarEngine(),
        clock=_Clock(),
        settings=settings,
    )

    def apply(*ops: object) -> None:
        service.apply(ChangeSet(ops=ops), dry_run=False, actor=ADMIN, reason="compat")  # pyright: ignore[reportArgumentType]

    apply(
        UpsertEntity(entity=FAMILY, attrs={}),
        UpsertEntity(entity=ASSISTANT, attrs={}),
        UpsertEntity(entity=HOUSEHOLD, attrs={}),
        SetDefaultRoles(roles=("family",)),
        RegisterApp(manifest=_manifest_v2()),
    )
    service.provision("alice@example.com", name="Alice", actor=PORTAL)
    service.provision("bob@example.com", name="Bob", actor=PORTAL)
    service.provision("carol@example.com", name="Carol", actor=PORTAL)
    apply(
        AssignMembership(
            member=EntityRef("Hermes::User", "carol@example.com"),
            parent=EntityRef("Hermes::Role", "example-editor"),
        ),
        SyncEntraGroups(email="alice@example.com", groups=(EntraGroup(id=ENTRA_GROUP, name="Staff"),)),
        UpsertLink(
            link=LinkRecord(id="docs", title="Docs", url="https://example.com/docs", roles=("family",))
        ),
        GrantPolicy(
            principal=EntityRef("Hermes::Group", ENTRA_GROUP),
            action="profile.view",
            resource=HOUSEHOLD,
            resource_type="Hermes::Profile",
        ),
        GrantPolicy(
            principal=EntityRef("Hermes::User", "carol@example.com"),
            action="profile.view",
            resource=None,
            resource_type="Hermes::Profile",
        ),
        GrantPolicy(
            effect="forbid",
            principal=EntityRef("Hermes::User", "carol@example.com"),
            action="profile.view",
            resource=ASSISTANT,
            resource_type="Hermes::Profile",
        ),
        SetUserState(email="bob@example.com", state="disabled"),
    )
    service.publish()
    return config


@dataclass(frozen=True, slots=True)
class Probe:
    """One user as the host app would present them: verified email and group ids (None = unknown)."""

    principal: str
    groups: tuple[str, ...] | None


_PROBES = (
    Probe("alice@example.com", (ENTRA_GROUP,)),
    Probe("alice@example.com", (OTHER_GROUP,)),
    Probe("alice@example.com", None),
    Probe("bob@example.com", ()),  # disabled
    Probe("carol@example.com", ()),
    Probe("nobody@example.com", ()),
)
_ACTIONS = (("Hermes", "profile.view"), ("Hermes", "profile.chat.read"), ("ExampleApp", "feature.use"))
_RESOURCES = ("assistant", "household")
_CONTEXT = {"client": "web", "app": "example-app"}


def _groups(probe: Probe) -> list[str] | None:
    return None if probe.groups is None else list(probe.groups)


def _spec() -> dict[str, object]:
    return {
        "app": "example-app",
        "requests": [
            {
                "principal": p.principal,
                "groups": _groups(p),
                "action": list(action),
                "resource": ["Hermes::Profile", res],
                "context": _CONTEXT,
            }
            for p in _PROBES
            for action in _ACTIONS
            for res in _RESOURCES
        ],
        "allowed": [
            {
                "principal": p.principal,
                "groups": _groups(p),
                "action": ["Hermes", "profile.view"],
                "resource_type": "Hermes::Profile",
            }
            for p in _PROBES
        ],
        "roles": [{"principal": p.principal, "groups": _groups(p)} for p in _PROBES],
    }


def _ours(config: Path) -> dict[str, Any]:
    """The same questions as ``_spec`` asked of this code's client, in the loader's output shape."""
    client = from_config(config, app="example-app")
    decisions: list[dict[str, object]] = []
    for p in _PROBES:
        for action in _ACTIONS:
            for res in _RESOURCES:
                d = client.is_authorized(
                    Request(
                        principal=p.principal,
                        groups=None if p.groups is None else frozenset(p.groups),
                        action=ActionRef(*action),
                        resource=EntityRef("Hermes::Profile", res),
                        context=_CONTEXT,
                    )
                )
                decisions.append({"allow": d.allow, "reasons": sorted(d.reasons), "generation": d.generation})
    view = ActionRef("Hermes", "profile.view")
    return {
        "decisions": decisions,
        "allowed": [
            sorted(client.allowed(p.principal, _groups(p), view, "Hermes::Profile")) for p in _PROBES
        ],
        "roles": [sorted(client.roles_of(p.principal, _groups(p))) for p in _PROBES],
        "generation": client.generation,
    }


def _published_answers(published: Path, client: PublishedClient, tmp_path: Path) -> dict[str, Any]:
    requests = tmp_path / "requests.json"
    requests.write_text(json.dumps(_spec()))
    loader = Path(__file__).with_name("loader_010.py")
    return json.loads(client.run(str(loader), str(published), str(requests)))


def test_published_v2_snapshot_decides_identically_in_client_0_1_1(
    published: Path, published_client: PublishedClient, tmp_path: Path
) -> None:
    theirs = _published_answers(published, published_client, tmp_path)
    assert theirs == _ours(published)
    allows = [d["allow"] for d in theirs["decisions"]]
    assert any(allows), "the scenario must exercise at least one allow"
    assert not all(allows), "the scenario must exercise at least one deny"


def test_disabled_user_is_denied_everywhere_by_both_clients(
    published: Path, published_client: PublishedClient, tmp_path: Path
) -> None:
    theirs = _published_answers(published, published_client, tmp_path)
    per_probe = len(_ACTIONS) * len(_RESOURCES)
    index = [p.principal for p in _PROBES].index("bob@example.com")
    bob = theirs["decisions"][index * per_probe : (index + 1) * per_probe]
    assert len(bob) == per_probe
    assert not any(d["allow"] for d in bob)
    assert theirs["roles"][index] == []
    assert theirs["allowed"][index] == []
    assert _ours(published)["roles"][index] == []

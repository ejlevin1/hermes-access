"""Fakes: an in-memory ``AdminApi``, a fake Hermes ctx and settings/deps builders."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.reports import (
    ChangeResult,
    CheckRequest,
    CheckResult,
    EntityRecord,
    ImpactReport,
    PublishResult,
    SyncReport,
)
from hermes_access_client.domain.refs import EntityRef
from hermes_access_client.domain.settings import AccessSettings

from .api.deps import ApiDeps
from .api.errors import ApiError
from .ports import VerifiedIdentity
from .runtime import Deps


@dataclass
class FakeAdmin:
    """Records calls; ``sync_generation`` is what ``sync`` reports."""

    sync_generation: int | None = None
    calls: list[tuple[str, Any]] = field(default_factory=list)

    def sync(self) -> SyncReport:
        self.calls.append(("sync", None))
        return SyncReport(generation=self.sync_generation)

    def publish(self) -> PublishResult:
        self.calls.append(("publish", None))
        return PublishResult(
            generation=1, published_at=datetime.now(UTC), sinks=(), policy_count=0, entity_count=0
        )

    def apply(self, change: ChangeSet, *, dry_run: bool, actor: Actor, reason: str) -> ChangeResult:
        self.calls.append(("apply", (change, dry_run, actor, reason)))
        return ChangeResult(
            impact=ImpactReport(), tests=(), generation=None if dry_run else 2, applied=not dry_run
        )

    def impact(self, change: ChangeSet) -> ImpactReport:
        self.calls.append(("impact", change))
        return ImpactReport(evaluated=3)

    def check(self, req: CheckRequest) -> CheckResult:
        self.calls.append(("check", req))
        return CheckResult(allow=True, policy_ids=("p1",), generation=4)

    def show_entity(self, kind: str, id: str) -> EntityRecord:
        self.calls.append(("show_entity", (kind, id)))
        return EntityRecord(ref=EntityRef("Hermes::User", id))

    def list_entities(self, kind: str) -> tuple[()]:
        self.calls.append(("list_entities", kind))
        return ()

    def list_policies(self) -> tuple[()]:
        self.calls.append(("list_policies", None))
        return ()

    def show_policy(self, id: str) -> None:
        self.calls.append(("show_policy", id))

    def list_apps(self) -> tuple[()]:
        self.calls.append(("list_apps", None))
        return ()

    def show_app(self, name: str) -> None:
        self.calls.append(("show_app", name))

    def audit(self, since: object, who: object) -> tuple[()]:
        self.calls.append(("audit", (since, who)))
        return ()


class FakeCtx:
    """The slice of Hermes' PluginContext the plugin uses."""

    def __init__(self, profile: str) -> None:
        self.profile_name = profile
        self.tools: dict[str, dict[str, Any]] = {}

    def register_tool(
        self, *, name: str, toolset: str, schema: dict[str, Any], handler: Any, **kw: Any
    ) -> None:
        self.tools[name] = {"toolset": toolset, "schema": schema, "handler": handler, **kw}


def make_settings(tmp_path: Path, profiles: tuple[str, ...]) -> AccessSettings:
    snap = {"kind": "file", "path": str(tmp_path / "snap.json")}
    return AccessSettings.model_validate(
        {
            "v": 1,
            "store": {"path": str(tmp_path / "store.db")},
            "snapshot": {"sinks": [snap], "source": snap},
            "inventory": {"hermes_home": str(tmp_path / "home")},
            "tools": {"profiles": list(profiles)},
        }
    )


@dataclass
class World:
    """Mutable test world: the settings the plugin sees now, the fake admin and the snapshot generation."""

    settings: AccessSettings | Exception
    admin: FakeAdmin = field(default_factory=FakeAdmin)
    published: int | None = None
    session: str = "sess-1"
    api: ApiDeps | None = None

    def deps(self) -> Deps:
        def load() -> AccessSettings:
            if isinstance(self.settings, Exception):
                raise self.settings
            return self.settings

        return Deps(
            load_settings=load,
            build_admin=lambda _s: self.admin,  # type: ignore[arg-type]
            session_id=lambda: self.session,
            published_generation=lambda _s: self.published,
            api=self.api,
        )


@dataclass
class FakeVerifier:
    """``TokenVerifier``: ``identities`` maps a JWT to its identity; anything else is 401 ``jwt_invalid``;
    ``admin=True`` with a portal identity is 403 ``admin_required``; ``error`` (if set) is raised first."""

    identities: dict[str, VerifiedIdentity] = field(default_factory=dict[str, VerifiedIdentity])
    error: ApiError | None = None
    calls: list[tuple[str, bool]] = field(default_factory=list[tuple[str, bool]])

    def verify(self, jwt: str, *, admin: bool) -> VerifiedIdentity:
        self.calls.append((jwt, admin))
        if self.error is not None:
            raise self.error
        identity = self.identities.get(jwt)
        if identity is None:
            raise ApiError(401, "jwt_invalid", "invalid token")
        if admin and identity.aud_kind != "admin":
            raise ApiError(403, "admin_required", "admin access required")
        return identity


@dataclass
class FakeSecrets:
    """``SecretReader`` over a dict (never the real secret source)."""

    values: dict[str, str] = field(default_factory=dict[str, str])

    def get(self, name: str) -> str | None:
        return self.values.get(name)


@dataclass
class FakeKeyFetcher:
    """``KeyFetcher``: ``bodies`` by URL; a missing URL raises ``OSError``; ``calls`` records each fetch."""

    bodies: dict[str, bytes] = field(default_factory=dict[str, bytes])
    calls: list[str] = field(default_factory=list[str])

    def fetch(self, url: str) -> bytes:
        self.calls.append(url)
        if url not in self.bodies:
            raise OSError(f"unreachable: {url}")
        return self.bodies[url]


@dataclass
class FakeClock:
    """``Clock`` at ``t`` seconds; ``advance`` moves it forward."""

    t: float = 1_800_000_000.0

    def now(self) -> float:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += seconds


def fake_api_deps(
    *,
    verifier: FakeVerifier | None = None,
    secrets: FakeSecrets | None = None,
    clock: FakeClock | None = None,
) -> ApiDeps:
    """``ApiDeps`` over fakes; the API settings file is missing (None) unless a test replaces the loader."""
    chosen = verifier or FakeVerifier()
    return ApiDeps(
        load_api_settings=lambda: None,
        build_verifier=lambda _s: chosen,
        secrets=secrets or FakeSecrets(),
        keys=FakeKeyFetcher(),
        clock=clock or FakeClock(),
    )

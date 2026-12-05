from __future__ import annotations

import sqlite3
import stat
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.domain.changes import (
    Actor,
    AddPolicy,
    AssignMembership,
    ChangeOp,
    ChangeSet,
    RegisterApp,
    RemoveEntity,
    SetAttr,
    UpsertEntity,
)
from hermes_access_admin.domain.errors import ConflictError, NotFoundError, SchemaVersionError
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.refs import EntityRef

pytestmark = pytest.mark.adapter
ALICE = EntityRef("Hermes::User", "alice@example.com")
BOB = EntityRef("Hermes::User", "bob@example.com")
FAMILY = EntityRef("Hermes::Role", "family")
ASSISTANT = EntityRef("Hermes::Profile", "assistant")
ACTOR = Actor(kind="cli", name="alice@example.com")
PERMIT = "permit(principal, action, resource);"


@pytest.fixture
def repo(tmp_path: Path) -> SqliteAccessRepository:
    return SqliteAccessRepository(tmp_path / "state" / "store.sqlite")


def _apply(repo: SqliteAccessRepository, *ops: ChangeOp) -> int:
    return repo.apply(ChangeSet(ops=ops), actor=ACTOR, reason="test")


def test_store_is_created_0600_with_wal(repo: SqliteAccessRepository) -> None:
    assert stat.S_IMODE(repo.path.stat().st_mode) == 0o600
    with sqlite3.connect(repo.path) as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert repo.health().mode_ok


def test_fresh_store_is_generation_zero_and_empty(repo: SqliteAccessRepository) -> None:
    state = repo.load_state()
    assert (state.generation, state.entities, state.policies, state.apps) == (0, (), (), ())


def test_each_apply_bumps_generation_once_and_writes_one_audit_row(repo: SqliteAccessRepository) -> None:
    first = _apply(
        repo, AssignMembership(member=ALICE, parent=FAMILY), AddPolicy(id="p", text=PERMIT, owner="admin")
    )
    assert first == 1
    assert _apply(repo, SetAttr(entity=ALICE, name="name", value="Alice")) == 2
    entries = repo.audit(None, None)
    assert [e.generation for e in entries] == [2, 1]
    assert entries[1].outcome == "applied"
    assert len(entries[1].change.ops) == 2
    assert entries[0].actor == ACTOR


def test_state_round_trips_entities_memberships_policies_and_apps(
    repo: SqliteAccessRepository, make_manifest: Callable[..., Manifest]
) -> None:
    _apply(
        repo,
        AssignMembership(member=ALICE, parent=FAMILY),
        UpsertEntity(entity=ASSISTANT, attrs={"tier": "premium", "tags": ["home"]}),
        RegisterApp(manifest=make_manifest()),
    )
    state = repo.load_state()
    alice = next(e for e in state.entities if e.ref == ALICE)
    assert alice.parents == (FAMILY,)
    assert alice.attrs["email"] == "alice@example.com"
    profile = next(e for e in state.entities if e.ref == ASSISTANT)
    assert profile.attrs["tier"] == "premium"
    assert profile.attrs["risk"] == "none"
    assert [p.id for p in state.policies] == ["example-feature"]
    assert state.policies[0].owner == "app:example-app"
    assert [a.name for a in state.apps] == ["example-app"]


def test_rejected_op_writes_nothing_and_keeps_generation(repo: SqliteAccessRepository) -> None:
    _apply(repo, AssignMembership(member=ALICE, parent=FAMILY))
    with pytest.raises(NotFoundError):
        _apply(repo, AssignMembership(member=BOB, parent=FAMILY), RemoveEntity(entity=ASSISTANT))
    state = repo.load_state()
    assert state.generation == 1
    assert {e.ref for e in state.entities} == {ALICE, FAMILY}
    assert len(repo.audit(None, None)) == 1


def test_duplicate_policy_is_a_conflict(repo: SqliteAccessRepository) -> None:
    _apply(repo, AddPolicy(id="p", text=PERMIT, owner="admin"))
    with pytest.raises(ConflictError, match="already exists"):
        _apply(repo, AddPolicy(id="p", text=PERMIT, owner="admin"))


def test_audit_filters_by_actor_and_time(tmp_path: Path) -> None:
    clock = [datetime(2026, 1, 1, tzinfo=UTC)]
    repo = SqliteAccessRepository(tmp_path / "s.sqlite", now=lambda: clock[0])
    repo.apply(ChangeSet(ops=(AssignMembership(member=ALICE, parent=FAMILY),)), actor=ACTOR, reason="one")
    clock[0] += timedelta(days=2)
    agent = Actor(kind="agent", name="assistant", session_id="s1")
    repo.apply(ChangeSet(ops=(AssignMembership(member=BOB, parent=FAMILY),)), actor=agent, reason="two")
    assert [e.reason for e in repo.audit(None, "assistant")] == ["two"]
    assert repo.audit(None, "assistant")[0].actor == agent
    assert [e.reason for e in repo.audit(datetime(2026, 1, 2), None)] == ["two"]


def test_older_code_refuses_a_newer_schema(tmp_path: Path) -> None:
    path = tmp_path / "s.sqlite"
    repo = SqliteAccessRepository(path)
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
    with pytest.raises(SchemaVersionError):
        _apply(repo, AssignMembership(member=ALICE, parent=FAMILY))
    with pytest.raises(SchemaVersionError):
        repo.load_state()
    with pytest.raises(SchemaVersionError):
        SqliteAccessRepository(path)


def test_concurrent_writers_serialise(tmp_path: Path) -> None:
    path = tmp_path / "s.sqlite"
    SqliteAccessRepository(path)
    errors: list[BaseException] = []

    def work(index: int) -> None:
        try:
            repo = SqliteAccessRepository(path)
            for n in range(5):
                _apply(repo, AddPolicy(id=f"p{index}-{n}", text=PERMIT, owner="admin"))
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    final = SqliteAccessRepository(path)
    assert final.load_state().generation == 20
    assert len(final.load_state().policies) == 20
    assert sorted(e.generation or 0 for e in final.audit(None, None)) == list(range(1, 21))

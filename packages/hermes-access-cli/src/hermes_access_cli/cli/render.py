"""Rendering of admin results: ``--format json`` (the models dumped) or plain text."""

import json
from collections.abc import Callable
from typing import TypeVar

import typer
from hermes_access_admin.domain.reports import (
    AppRecord,
    AuditEntry,
    ChangeResult,
    CheckResult,
    DoctorReport,
    EntityRecord,
    ImpactEntry,
    ImpactReport,
    PolicyRecord,
    PolicyTestResult,
    PublishResult,
    SyncReport,
    ValidationReport,
)
from pydantic import TypeAdapter

from hermes_access_cli.cli.options import Format

T = TypeVar("T")


def jsonable(value: object) -> object:
    """``model_dump(mode="json")`` of any result model (they are pydantic-compatible dataclasses)."""
    return TypeAdapter(type(value)).dump_python(value, mode="json")


def emit(value: T, fmt: Format, as_text: Callable[[T], str]) -> None:
    """Print ``value`` as JSON or through ``as_text``."""
    typer.echo(json.dumps(jsonable(value), indent=2) if fmt is Format.json else as_text(value))


def entities_text(records: tuple[EntityRecord, ...]) -> str:
    """One entity id per line."""
    return "\n".join(r.ref.id for r in records) or "(none)"


def entity_text(rec: EntityRecord) -> str:
    """An entity with attributes and parents."""
    lines = [str(rec.ref)]
    lines += [f"  {k} = {json.dumps(v)}" for k, v in sorted(rec.attrs.items())]
    lines += [f"  member of {p}" for p in rec.parents]
    return "\n".join(lines)


def policies_text(records: tuple[PolicyRecord, ...]) -> str:
    """One policy per line: id, owner, state."""
    rows = [f"{p.id}\t{p.owner}\t{'enabled' if p.enabled else 'disabled'}" for p in records]
    return "\n".join(rows) or "(none)"


def policy_text(rec: PolicyRecord) -> str:
    """A policy with its text."""
    state = "enabled" if rec.enabled else "disabled"
    return f"{rec.id} (owner {rec.owner}, {state})\n{rec.text}"


def apps_text(records: tuple[AppRecord, ...]) -> str:
    """One app per line."""
    return "\n".join(f"{a.name}\t{a.namespace}" for a in records) or "(none)"


def app_text(rec: AppRecord) -> str:
    """An app with its manifest."""
    return f"{rec.name} (namespace {rec.namespace})\n{rec.manifest_json}"


def _impact_line(sign: str, e: ImpactEntry) -> str:
    return f"  {sign} {e.principal} {e.action} {e.resource}"


def impact_text(report: ImpactReport) -> str:
    """Who gains and loses what."""
    lines = [f"impact: {len(report.gained)} gained, {len(report.lost)} lost ({report.evaluated} evaluated)"]
    lines += [_impact_line("+", e) for e in report.gained]
    lines += [_impact_line("-", e) for e in report.lost]
    return "\n".join(lines)


def tests_text(results: tuple[PolicyTestResult, ...]) -> str:
    """Policy test results, failures marked."""
    rows = [f"  {'ok  ' if t.passed else 'FAIL'} {t.app}: {t.name} (expect {t.expect})" for t in results]
    passed = sum(t.passed for t in results)
    return "\n".join([f"policy tests: {passed}/{len(results)} passed", *rows])


def change_text(result: ChangeResult, *, dry_run: bool) -> str:
    """Impact, tests and what happened."""
    if dry_run:
        outcome = "dry run: nothing written"
    elif result.applied:
        outcome = f"applied (generation {result.generation})"
    else:
        outcome = "rejected: nothing written"
    return "\n".join([impact_text(result.impact), tests_text(result.tests), outcome])


def sync_text(report: SyncReport) -> str:
    """What sync added and removed."""
    lines = [f"+ {r}" for r in report.added] + [f"- {r}" for r in report.removed]
    lines.append(f"{len(report.added)} added, {len(report.removed)} removed, {report.unchanged} unchanged")
    return "\n".join(lines)


def check_text(result: CheckResult) -> str:
    """allow/deny, the deciding policies and the generation."""
    verdict = "allow" if result.allow else "deny"
    lines = [
        verdict,
        f"policies: {', '.join(result.policy_ids) or '(none)'}",
        f"generation: {result.generation}",
    ]
    return "\n".join([*lines, *(f"error: {e}" for e in result.errors)])


def audit_text(entries: tuple[AuditEntry, ...]) -> str:
    """One audited write per line."""
    rows = [
        f"{e.at.isoformat()}\t{e.actor.kind}:{e.actor.name}\t{e.outcome}\tgen {e.generation}\t{e.reason}"
        for e in entries
    ]
    return "\n".join(rows) or "(none)"


def publish_text(result: PublishResult) -> str:
    """The published snapshot."""
    return (
        f"published generation {result.generation} to {', '.join(result.sinks)} "
        f"({result.policy_count} policies, {result.entity_count} entities)"
    )


def doctor_text(report: DoctorReport) -> str:
    """One line per check."""
    return "\n".join(f"{'ok  ' if c.ok else 'FAIL'} {c.name} {c.detail}".rstrip() for c in report.checks)


def validation_text(report: ValidationReport) -> str:
    """ok, or one line per issue."""
    if report.ok:
        return "ok"
    return "\n".join(
        f"{i.code}: {i.message}" + (f" [{i.subject}]" if i.subject else "") for i in report.issues
    )

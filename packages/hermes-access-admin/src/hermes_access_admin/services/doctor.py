"""``doctor``: store, config and snapshot health checks built from the ports' status reports."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from hermes_access_client.domain.settings import AccessSettings, FileLocation

from hermes_access_admin.domain.reports import DoctorCheck, SinkStatus, StoreHealth


def _configured_paths(settings: AccessSettings) -> Iterable[tuple[str, Path]]:
    yield "store.path", settings.store.path
    yield "inventory.hermes_home", settings.inventory.hermes_home
    for index, sink in enumerate(settings.snapshot.sinks):
        if isinstance(sink, FileLocation):
            yield f"snapshot.sinks[{index}].path", sink.path
    if isinstance(settings.snapshot.source, FileLocation):
        yield "snapshot.source.path", settings.snapshot.source.path


def doctor_checks(
    settings: AccessSettings, store: StoreHealth, sinks: tuple[SinkStatus, ...]
) -> tuple[DoctorCheck, ...]:
    """Checks: absolute config paths, writable store, schema version, snapshot generation, 0600 modes."""
    relative = [name for name, path in _configured_paths(settings) if not path.is_absolute()]
    checks = [
        DoctorCheck(
            name="config-paths",
            ok=not relative,
            detail=f"not absolute: {', '.join(relative)}" if relative else "",
        ),
        DoctorCheck(name="store-writable", ok=store.writable, detail=store.path),
        DoctorCheck(
            name="schema-version",
            ok=store.schema_version == store.code_version,
            detail=f"store v{store.schema_version}, code v{store.code_version}",
        ),
        DoctorCheck(name="store-mode", ok=store.mode_ok, detail="store file must be 0600"),
    ]
    for sink in sinks:
        checks.append(
            DoctorCheck(
                name=f"snapshot-generation {sink.name}",
                ok=sink.generation == store.generation,
                detail=f"published {sink.generation}, store {store.generation}",
            )
        )
        checks.append(DoctorCheck(name=f"snapshot-mode {sink.name}", ok=sink.mode_ok, detail="must be 0600"))
    return tuple(checks)

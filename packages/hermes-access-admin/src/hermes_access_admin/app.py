"""Composition root of the admin: wires ``AdminService`` from ``AccessSettings``. Settings are found and
loaded by the client's ``app.load_settings`` (one shared loader)."""

from __future__ import annotations

from hermes_access_client.adapters.system_clock import SystemClock
from hermes_access_client.app import default_engine
from hermes_access_client.domain.settings import AccessSettings, FileLocation

from hermes_access_admin.adapters.file_sink import FileSnapshotSink
from hermes_access_admin.adapters.hermes_inventory import FsHermesInventory
from hermes_access_admin.adapters.sqlite_repository import SqliteAccessRepository
from hermes_access_admin.ports import SnapshotSink
from hermes_access_admin.services.admin_service import AdminService
from hermes_access_admin.services.validator import OfflineValidator


def build_sinks(settings: AccessSettings) -> tuple[SnapshotSink, ...]:
    """One sink per ``snapshot.sinks`` entry."""
    sinks: list[SnapshotSink] = []
    for location in settings.snapshot.sinks:
        if not isinstance(location, FileLocation):
            raise NotImplementedError("snapshot sink kind 'redis' is reserved (no lane builds it in 0.1)")
        sinks.append(FileSnapshotSink(location.path))
    return tuple(sinks)


def build_admin(settings: AccessSettings) -> AdminService:
    """The admin service for ``settings`` (paths already resolved by the loader)."""
    return AdminService(
        repository=SqliteAccessRepository(settings.store.path),
        sinks=build_sinks(settings),
        inventory=FsHermesInventory(settings.inventory.hermes_home),
        engine=default_engine(),
        clock=SystemClock(),
        settings=settings,
    )


def build_offline_validator() -> OfflineValidator:
    """Validation that needs no store: the bundled ``Hermes::`` schema and the client's engine."""
    return OfflineValidator(engine=default_engine())

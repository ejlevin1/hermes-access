"""Settings v1 (``AccessSettings``): the one config file shared by client, admin, CLI and plugin."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.resolve import expand_path
from hermes_access_client.domain.versioned import parse_versioned

SETTINGS_VERSION = 1

_STRICT = ConfigDict(frozen=True, extra="forbid")


class StoreSettings(BaseModel):
    """The admin's SQLite store."""

    model_config = _STRICT

    path: Path


class FileLocation(BaseModel):
    """A snapshot file (as sink: written atomically by publish; as source: read and reloaded by clients)."""

    model_config = _STRICT

    kind: Literal["file"] = "file"
    path: Path


class RedisLocation(BaseModel):
    """Reserved: a Redis key. The URL (a secret) is only ever read from the env var named by ``url_env``."""

    model_config = _STRICT

    kind: Literal["redis"]
    url_env: str = Field(pattern=r"^[A-Z_][A-Z0-9_]*$")
    key: str = "hermes-access:snapshot"


Location = Annotated[FileLocation | RedisLocation, Field(discriminator="kind")]


class SnapshotSettings(BaseModel):
    """Where publish writes (``sinks``) and where clients read (``source``)."""

    model_config = _STRICT

    sinks: tuple[Location, ...] = Field(min_length=1)
    source: Location


class InventorySettings(BaseModel):
    """The Hermes install whose profiles and boards ``sync`` inventories."""

    model_config = _STRICT

    hermes_home: Path = Path("~/.hermes")


class ToolsSettings(BaseModel):
    """The Hermes profiles that get the plugin's opt-in agent tools (none by default)."""

    model_config = _STRICT

    profiles: tuple[str, ...] = ()


class AuditSettings(BaseModel):
    """Which client denials are logged: ``none``, a ``sample``, or ``all``."""

    model_config = _STRICT

    log_denials: Literal["none", "sample", "all"] = "sample"


class AccessSettings(BaseModel):
    """Settings v1 (``extra="forbid"``). Paths are as written until ``resolved`` is applied by the loader."""

    model_config = _STRICT

    v: Literal[1] = 1
    store: StoreSettings
    snapshot: SnapshotSettings
    inventory: InventorySettings = InventorySettings()
    tools: ToolsSettings = ToolsSettings()
    audit: AuditSettings = AuditSettings()

    def resolved(self, *, base_dir: Path, home: Path) -> AccessSettings:
        """Return a copy with every path expanded (``~`` -> ``home``, relative -> ``base_dir``)."""

        def fix(path: Path) -> Path:
            return expand_path(path, base_dir=base_dir, home=home)

        def fix_location(loc: FileLocation | RedisLocation) -> FileLocation | RedisLocation:
            return loc.model_copy(update={"path": fix(loc.path)}) if isinstance(loc, FileLocation) else loc

        snapshot = SnapshotSettings(
            sinks=tuple(fix_location(s) for s in self.snapshot.sinks),
            source=fix_location(self.snapshot.source),
        )
        return self.model_copy(
            update={
                "store": StoreSettings(path=fix(self.store.path)),
                "snapshot": snapshot,
                "inventory": InventorySettings(hermes_home=fix(self.inventory.hermes_home)),
            }
        )


def parse_settings(raw: object) -> AccessSettings:
    """Validate decoded YAML as Settings v1; newer ``v`` or invalid fields raise ``ConfigError``."""
    return parse_versioned(
        raw, AccessSettings, supported=SETTINGS_VERSION, error=ConfigError, what="settings"
    )

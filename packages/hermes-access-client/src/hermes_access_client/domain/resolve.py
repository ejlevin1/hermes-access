"""Pure path rules for the access-control config (no ``os.environ``: callers pass the env values in).

Search order: explicit path / ``--config`` > ``HERMES_ACCESS_CONFIG`` > ``$HERMES_REAL_HOME/.hermes/<file>`` >
``<pwd home>/.hermes/<file>``. ``~`` expands to ``HERMES_REAL_HOME`` when set, else the pwd home (Hermes runs
profiles with a rewritten ``HOME``, so ``HOME`` is never used). Relative paths inside the config file resolve
against the config file's own directory.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from hermes_access_client.domain.errors import ConfigError

CONFIG_FILE_NAME = ".hermes/hermes-access-control.yaml"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfigLookup:
    """The inputs of the search: explicit path, the two env values (None when unset/empty) and the pwd
    home."""

    explicit: Path | None = None
    env_config: str | None = None
    real_home: str | None = None
    pwd_home: Path

    @property
    def home(self) -> Path:
        """The home ``~`` means: ``HERMES_REAL_HOME`` when set, else the pwd home."""
        return Path(self.real_home) if self.real_home else self.pwd_home


def expand_path(raw: str | Path, *, base_dir: Path, home: Path) -> Path:
    """Expand ``~``/``~/x`` against ``home``; keep absolute paths; resolve relative ones against
    ``base_dir``."""
    text = str(raw)
    if text == "~":
        return home
    if text.startswith("~/"):
        return home / text[2:]
    path = Path(text)
    return path if path.is_absolute() else base_dir / path


def config_candidates(lookup: ConfigLookup) -> tuple[Path, ...]:
    """The config paths to try, in order. An explicit path or ``HERMES_ACCESS_CONFIG`` is the only
    candidate."""
    home = lookup.home
    if lookup.explicit is not None:
        return (expand_path(lookup.explicit, base_dir=Path(), home=home),)
    if lookup.env_config:
        return (expand_path(lookup.env_config, base_dir=Path(), home=home),)
    homes = [Path(lookup.real_home)] if lookup.real_home else []
    homes.append(lookup.pwd_home)
    return tuple(dict.fromkeys(h / CONFIG_FILE_NAME for h in homes))


def choose_config(lookup: ConfigLookup, exists: Callable[[Path], bool]) -> Path:
    """Return the first candidate that ``exists``; raise ``ConfigError`` naming every candidate tried."""
    candidates = config_candidates(lookup)
    for candidate in candidates:
        if exists(candidate):
            return candidate
    tried = ", ".join(str(c) for c in candidates)
    raise ConfigError(f"no hermes-access config found (tried: {tried})")

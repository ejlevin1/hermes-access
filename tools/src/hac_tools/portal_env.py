"""Where the portal's host env file lives, and whether it is safe to use (pure rules plus a stat).

Search order: `--env-file` > `$HERMES_ACCESS_PORTAL_ENV` > `<home>/.hermes/hermes-access-portal.env`, where
`<home>` is `$HERMES_REAL_HOME` when set, else the account home from the passwd db (Hermes rewrites `HOME`,
so `HOME` is never used; the same rule as the client's config lookup). For one release, a missing default
file falls back to the legacy `portal/deploy/.env` inside the checkout, with a warning. Host config never
lives in the checkout: deploys move it between tags and a re-clone or clean would lose it.
"""

import stat
from dataclasses import dataclass
from pathlib import Path

from hac_tools.portal import PortalError

ENV_VAR = "HERMES_ACCESS_PORTAL_ENV"
REAL_HOME_VAR = "HERMES_REAL_HOME"
ENV_FILE_NAME = Path(".hermes/hermes-access-portal.env")
LEGACY_ENV_FILE = Path("portal/deploy/.env")
_GROUP_OTHER_BITS = 0o077


@dataclass(frozen=True, slots=True, kw_only=True)
class EnvFileLookup:
    """Inputs of the search: the `--env-file` value, `$HERMES_ACCESS_PORTAL_ENV` and `$HERMES_REAL_HOME`
    (None when unset or empty), the passwd home, the caller's cwd (for relative paths) and the checkout
    root."""

    explicit: Path | None = None
    env_value: str | None = None
    real_home: str | None = None
    pwd_home: Path
    cwd: Path
    root: Path

    @property
    def home(self) -> Path:
        """The home `~` means: `HERMES_REAL_HOME` when set, else the passwd home."""
        return Path(self.real_home) if self.real_home else self.pwd_home


@dataclass(frozen=True, slots=True)
class EnvFileChoice:
    """The env file to use, plus the warning to print once (legacy fallback only)."""

    path: Path
    warning: str | None = None


def default_env_file(home: Path) -> Path:
    """`<home>/.hermes/hermes-access-portal.env`."""
    return home / ENV_FILE_NAME


def _expand(raw: str | Path, lookup: EnvFileLookup) -> Path:
    text = str(raw)
    if text == "~":
        return lookup.home
    if text.startswith("~/"):
        return lookup.home / text[2:]
    path = Path(text)
    return path if path.is_absolute() else lookup.cwd / path


def migration_command(legacy: Path, new_path: Path) -> str:
    """The one-line move from the legacy checkout file to `new_path` (mode 0600)."""
    return f"install -m 600 {legacy} {new_path} && rm {legacy}"


def _candidate(lookup: EnvFileLookup) -> EnvFileChoice:
    if lookup.explicit is not None:
        return EnvFileChoice(_expand(lookup.explicit, lookup))
    if lookup.env_value:
        return EnvFileChoice(_expand(lookup.env_value, lookup))
    new_path = default_env_file(lookup.home)
    legacy = lookup.root / LEGACY_ENV_FILE
    if new_path.exists() or not legacy.exists():
        return EnvFileChoice(new_path)
    warning = (
        f"warning: using the legacy env file {legacy}; host config moves out of the checkout to {new_path}. "
        f"move it: {migration_command(legacy, new_path)}"
    )
    return EnvFileChoice(legacy, warning)


def check_mode(path: Path) -> None:
    """Raise unless `path` is a regular file with no group/other permission bits (mode 0600)."""
    try:
        info = path.stat()
    except FileNotFoundError as exc:
        msg = f"env file {path} not found; create it from portal/deploy/.env.example (mode 0600)"
        raise PortalError(msg) from exc
    except OSError as exc:
        msg = f"cannot stat env file {path}: {exc.strerror}"
        raise PortalError(msg) from exc
    if not stat.S_ISREG(info.st_mode):
        msg = f"env file {path} is not a regular file"
        raise PortalError(msg)
    mode = stat.S_IMODE(info.st_mode)
    if mode & _GROUP_OTHER_BITS:
        msg = f"env file {path} has mode {mode:04o}; it must be 0600 (chmod 600 {path})"
        raise PortalError(msg)


def locate_env_file(lookup: EnvFileLookup) -> EnvFileChoice:
    """Pick the env file (see the module doc) and refuse it unless it exists with mode 0600."""
    choice = _candidate(lookup)
    if lookup.explicit is None and not lookup.env_value and not choice.path.exists():
        legacy = lookup.root / LEGACY_ENV_FILE
        msg = (
            f"no portal env file: neither {choice.path} nor the legacy {legacy} exists; "
            f"create {choice.path} from portal/deploy/.env.example (mode 0600) or pass --env-file"
        )
        raise PortalError(msg)
    check_mode(choice.path)
    return choice

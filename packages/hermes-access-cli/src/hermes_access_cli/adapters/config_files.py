"""Writes and inspects the access-control config file."""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from hermes_access_admin.domain.reports import ValidationIssue, ValidationReport
from hermes_access_client.domain.api_settings import parse_api_settings
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.settings import AccessSettings, FileLocation

from hermes_access_cli.domain.errors import InputError

OWNER_ONLY = 0o600

CONFIG_TEMPLATE = """\
# hermes-access settings v1. Relative paths resolve against this file's directory.
v: 1
store:
  path: hermes-access.db
snapshot:
  sinks:
    - kind: file
      path: access-snapshot.json
  source:
    kind: file
    path: access-snapshot.json
inventory:
  hermes_home: ~/.hermes
tools:
  profiles: []
audit:
  log_denials: sample
"""


def write_config(path: Path, *, force: bool) -> None:
    """Write the v1 template to ``path`` with mode 0600; refuse to overwrite unless ``force``."""
    if path.exists() and not force:
        raise InputError(f"{path} already exists (use --force to overwrite)")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(CONFIG_TEMPLATE)
    path.chmod(OWNER_ONLY)


def _writable_dir(directory: Path) -> bool:
    probe = directory
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return probe.is_dir() and os.access(probe, os.W_OK)


def _issue(code: str, message: str, subject: str) -> ValidationIssue:
    return ValidationIssue(code=code, message=message, subject=subject)


def _location_paths(settings: AccessSettings) -> tuple[tuple[str, Path], ...]:
    found = [("store", settings.store.path)]
    for i, sink in enumerate(settings.snapshot.sinks):
        if isinstance(sink, FileLocation):
            found.append((f"snapshot.sinks[{i}]", sink.path))
    return tuple(found)


def inspect_config(path: Path, settings: AccessSettings) -> ValidationReport:
    """Check a parsed config: file mode 0600 and writable locations (store and sinks)."""
    issues: list[ValidationIssue] = []
    mode = path.stat().st_mode & 0o777
    if mode != OWNER_ONLY:
        issues.append(_issue("mode", f"config mode is {mode:04o}, expected 0600", str(path)))
    for name, target in _location_paths(settings):
        if target.is_dir():
            issues.append(_issue("path", f"{target} is a directory", name))
        elif not (os.access(target, os.W_OK) if target.exists() else _writable_dir(target.parent)):
            issues.append(_issue("writable", f"{target} is not writable", name))
    return ValidationReport(issues=tuple(issues))


def inspect_api_config(path: Path) -> ValidationReport:
    """Check ``hermes-access-api.yaml``: it exists, mode 0600 and parses as ``ApiSettings`` v1.

    Only the *name* of the token variable is part of the file; no token is read or printed."""
    if not path.is_file():
        return ValidationReport(issues=(_issue("missing", f"{path} not found", str(path)),))
    issues: list[ValidationIssue] = []
    mode = path.stat().st_mode & 0o777
    if mode != OWNER_ONLY:
        issues.append(_issue("mode", f"API config mode is {mode:04o}, expected 0600", str(path)))
    try:
        parse_api_settings(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (yaml.YAMLError, OSError) as exc:
        issues.append(_issue("parse", f"{path} cannot be read as YAML: {exc}", str(path)))
    except ConfigError as exc:
        issues.append(_issue("schema", str(exc), str(path)))
    return ValidationReport(issues=tuple(issues))

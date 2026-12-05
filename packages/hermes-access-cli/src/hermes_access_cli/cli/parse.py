"""Pure parsers for command arguments (no I/O)."""

import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from hermes_access_admin.domain.reports import EntityKind
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.refs import (
    BOARD_TYPE,
    GROUP_TYPE,
    HERMES_NAMESPACE,
    PROFILE_TYPE,
    ROLE_TYPE,
    USER_TYPE,
    ActionRef,
    CedarValue,
    EntityRef,
)

from hermes_access_cli.domain.errors import InputError

KIND_TYPES: dict[EntityKind, str] = {
    "user": USER_TYPE,
    "group": GROUP_TYPE,
    "role": ROLE_TYPE,
    "profile": PROFILE_TYPE,
    "board": BOARD_TYPE,
}
_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_SINCE = re.compile(r"^(\d+)([smhdw])$")


def entity_ref(kind: EntityKind, ident: str) -> EntityRef:
    """The ref of ``ident`` of ``kind`` (users are keyed by lower-case email)."""
    return EntityRef(KIND_TYPES[kind], ident.lower() if kind == "user" else ident)


def parse_resource(text: str) -> EntityRef:
    """``Hermes::Profile::"household"`` or the short form ``profile:household``."""
    if '"' in text:
        try:
            return EntityRef.parse(text)
        except HermesAccessError as exc:
            raise InputError(str(exc)) from exc
    kind, sep, ident = text.partition(":")
    if not sep or not ident or kind not in KIND_TYPES:
        raise InputError(f'resource must be Type::"id" or <{"|".join(KIND_TYPES)}>:<id>, got {text!r}')
    return entity_ref(kind, ident)  # type: ignore[arg-type]  # narrowed by the membership test above


def parse_action(text: str) -> ActionRef:
    """``Hermes::Action::"profile.view"`` or the short form ``profile.view``."""
    if '"' not in text:
        return ActionRef(HERMES_NAMESPACE, text)
    try:
        return ActionRef.parse(text)
    except HermesAccessError as exc:
        raise InputError(str(exc)) from exc


def parse_context(items: Sequence[str]) -> dict[str, str]:
    """``key=value`` pairs into a mapping."""
    context: dict[str, str] = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise InputError(f"--ctx expects key=value, got {item!r}")
        context[key] = value
    return context


def parse_since(text: str, now: datetime) -> datetime:
    """``7d``/``12h``/``30m``/``2w`` before ``now``, or an ISO date/time (naive means UTC)."""
    match = _SINCE.match(text.strip())
    if match:
        return now - timedelta(seconds=int(match.group(1)) * _UNITS[match.group(2)])
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as exc:
        raise InputError(f"--since expects 7d, 12h, 30m or an ISO date, got {text!r}") from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def parse_value(text: str) -> CedarValue:
    """A JSON literal (``true``, ``3``, ``["a"]``) when ``text`` is one, else the string itself."""
    try:
        value: CedarValue = json.loads(text)
    except ValueError:
        return text
    return value

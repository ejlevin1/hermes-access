"""Handler plumbing: fresh settings per call, the profile re-check, args parsing, error mapping."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from hermes_access_admin.domain.changes import Actor
from hermes_access_admin.domain.errors import AccessAdminError
from hermes_access_admin.services.api import AdminApi
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.settings import AccessSettings
from pydantic import BaseModel, ValidationError
from pydantic_core import ErrorDetails

from .api.deps import ApiDeps
from .results import error_json, ok_json

log = logging.getLogger(__name__)

ArgsT = TypeVar("ArgsT", bound=BaseModel)


@dataclass(frozen=True, slots=True, kw_only=True)
class Deps:
    """Everything the plugin needs from the outside world (wired in ``wiring.py``; fakes in tests)."""

    load_settings: Callable[[], AccessSettings]
    build_admin: Callable[[AccessSettings], AdminApi]
    session_id: Callable[[], str]
    published_generation: Callable[[AccessSettings], int | None]
    api: ApiDeps | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolCall:
    """One authorised invocation: the admin facade and who is calling."""

    admin: AdminApi
    actor: Actor


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolSpec:
    """A tool: name, description, the args model (for the schema) and ``execute`` (parse + run)."""

    name: str
    description: str
    args_model: type[BaseModel]
    execute: Callable[[ToolCall, object], object]

    def schema(self) -> dict[str, object]:
        """Hermes tool schema (``name``, ``description``, JSON-schema ``parameters``)."""
        params = self.args_model.model_json_schema()
        params.pop("title", None)
        return {"name": self.name, "description": self.description, "parameters": params}


def tool(
    name: str, description: str, args_model: type[ArgsT], run: Callable[[ToolCall, ArgsT], object]
) -> ToolSpec:
    """Build a ``ToolSpec`` whose ``execute`` validates raw args with ``args_model`` then calls ``run``."""

    def execute(call: ToolCall, raw: object) -> object:
        return run(call, args_model.model_validate(raw or {}))

    return ToolSpec(name=name, description=description, args_model=args_model, execute=execute)


class ToolHandler:
    """``handler(args, **kwargs) -> str`` for one tool of one profile."""

    def __init__(self, spec: ToolSpec, profile: str, deps: Deps) -> None:
        self._spec = spec
        self._profile = profile
        self._deps = deps

    def __call__(self, args: object, **_kwargs: object) -> str:
        """Re-check the profile against fresh settings, parse ``args``, run, serialise."""
        try:
            settings = self._deps.load_settings()
            if self._profile not in settings.tools.profiles:
                return error_json(f"profile {self._profile!r} is not enabled for hermes-access tools")
            call = ToolCall(admin=self._deps.build_admin(settings), actor=self._actor())
            return ok_json(self._spec.execute(call, args))
        except ValidationError as exc:
            return error_json("invalid arguments: " + "; ".join(_issue(e) for e in exc.errors()))
        except (AccessAdminError, HermesAccessError) as exc:
            return error_json(str(exc))
        except Exception:
            log.exception("tool %s failed", self._spec.name)
            return error_json("internal error (see the Hermes log)")

    def _actor(self) -> Actor:
        return Actor(kind="agent", name=self._profile, session_id=self._deps.session_id() or None)


def _issue(err: ErrorDetails) -> str:
    return f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}"

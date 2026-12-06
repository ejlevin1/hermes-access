"""Per-invocation CLI state: the runtime (how to reach the admin) and the error guard."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from pathlib import Path
from typing import ParamSpec

import typer
from hermes_access_admin.domain.errors import AccessAdminError, OwnershipError
from hermes_access_admin.services.api import AdminApi
from hermes_access_client.domain.errors import ConfigError, HermesAccessError

from hermes_access_cli.domain.errors import HermesAccessCliError
from hermes_access_cli.domain.runtime import Runtime

EXIT_ERROR = 1
EXIT_USAGE = 2

P = ParamSpec("P")


@dataclass(frozen=True, slots=True)
class CliContext:
    """Stored in ``ctx.obj`` by the root callback."""

    config: Path | None
    runtime: Runtime

    def admin(self) -> AdminApi:
        """The admin facade for the global ``--config``."""
        return self.runtime.admin(self.config)


def cli_context(ctx: typer.Context) -> CliContext:
    """The ``CliContext`` the root callback stored."""
    obj: object = ctx.obj
    if not isinstance(obj, CliContext):  # pragma: no cover - the root callback always sets it
        raise TypeError("root callback did not run")
    return obj


def fail(message: str, code: int) -> typer.Exit:
    """Print one clear line to stderr and return the ``Exit`` to raise."""
    typer.echo(f"error: {message}", err=True)
    return typer.Exit(code)


def ownership_message(exc: OwnershipError) -> str:
    """The owner and the break-glass hint for a refused foreign-owned change."""
    return f"{exc} (owner: {exc.owner}); to override as an operator, add --override-owner REASON"


def guarded(func: Callable[P, None]) -> Callable[P, None]:
    """Turn expected errors into one stderr line and an exit code (2 config/usage, 1 the rest)."""

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> None:
        try:
            func(*args, **kwargs)
        except (ConfigError, HermesAccessCliError) as exc:
            raise fail(str(exc), EXIT_USAGE) from exc
        except OwnershipError as exc:
            raise fail(ownership_message(exc), EXIT_ERROR) from exc
        except (AccessAdminError, HermesAccessError) as exc:
            raise fail(str(exc), EXIT_ERROR) from exc

    return wrapper

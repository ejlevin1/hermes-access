"""``policy`` (list, show, add, enable, disable, remove, test) and ``app`` (register, list, show, remove)."""

from pathlib import Path
from typing import Annotated

import typer
from hermes_access_admin.domain.changes import (
    AddPolicy,
    ChangeOp,
    RegisterApp,
    RemoveApp,
    RemovePolicy,
    SetPolicyEnabled,
)
from hermes_access_client.domain.manifest import parse_manifest

from hermes_access_cli.adapters.files import read_document, read_text
from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.render import (
    app_text,
    apps_text,
    emit,
    policies_text,
    policy_text,
    tests_text,
)
from hermes_access_cli.cli.state import EXIT_ERROR, cli_context, guarded
from hermes_access_cli.domain.errors import InputError

policy_app = typer.Typer(no_args_is_help=True, help="Manage Cedar policies.")
app_app = typer.Typer(no_args_is_help=True, help="Manage registered apps.")

PolicyId = Annotated[str, typer.Argument(metavar="ID", help="Policy id.")]


def add_policy_op(policy_id: str, file: Path | None, text: str | None, owner: str) -> ChangeOp:
    """Delegate: ``AddPolicy`` from exactly one of ``--file`` and ``--text``."""
    if (file is None) == (text is None):
        raise InputError("give exactly one of --file and --text")
    body = text if text is not None else read_text(file) if file is not None else ""
    return AddPolicy(id=policy_id, text=body.strip(), owner=owner)


def register_op(manifest: Path) -> ChangeOp:
    """Delegate: ``RegisterApp`` from a manifest file (``ManifestError`` when invalid)."""
    return RegisterApp(manifest=parse_manifest(read_document(manifest)))


@policy_app.command("list")
@guarded
def policy_list(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """List every stored policy."""
    emit(cli_context(ctx).admin().list_policies(), fmt, policies_text)


@policy_app.command("show")
@guarded
def policy_show(ctx: typer.Context, policy_id: PolicyId, fmt: FormatOpt = Format.text) -> None:
    """Show one policy."""
    emit(cli_context(ctx).admin().show_policy(policy_id), fmt, policy_text)


@policy_app.command("add")
@guarded
def policy_add(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    policy_id: PolicyId,
    file: Annotated[Path | None, typer.Option("--file", help="Cedar file with the statement.")] = None,
    text: Annotated[str | None, typer.Option("--text", help="The Cedar statement.")] = None,
    owner: Annotated[str, typer.Option("--owner", help="admin or an app name.")] = "admin",
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Add a policy."""
    op = add_policy_op(policy_id, file, text, owner)
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=Format.text, override=override)


@policy_app.command("enable")
@guarded
def policy_enable(
    ctx: typer.Context,
    policy_id: PolicyId,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Enable a policy."""
    op = SetPolicyEnabled(id=policy_id, enabled=True)
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=Format.text, override=override)


@policy_app.command("disable")
@guarded
def policy_disable(
    ctx: typer.Context,
    policy_id: PolicyId,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Disable a policy (kept, never published)."""
    op = SetPolicyEnabled(id=policy_id, enabled=False)
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=Format.text, override=override)


@policy_app.command("remove")
@guarded
def policy_remove(
    ctx: typer.Context,
    policy_id: PolicyId,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Remove a policy."""
    apply_change(
        ctx, (RemovePolicy(id=policy_id),), dry_run=dry_run, reason=reason, fmt=Format.text, override=override
    )


@policy_app.command("test")
@guarded
def policy_test(
    ctx: typer.Context,
    policy_id: Annotated[
        str | None, typer.Option("--id", help="Only tests this policy takes part in.")
    ] = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Run the apps' manifest policy tests; exit 1 when one fails."""
    results = cli_context(ctx).admin().run_policy_tests(policy_id)
    emit(results, fmt, tests_text)
    if not all(r.passed for r in results):
        raise typer.Exit(EXIT_ERROR)


@app_app.command("register")
@guarded
def app_register(
    ctx: typer.Context,
    manifest: Annotated[Path, typer.Argument(help="Manifest v1 file (YAML or JSON).")],
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Register or update an app from its manifest."""
    apply_change(
        ctx, (register_op(manifest),), dry_run=dry_run, reason=reason, fmt=Format.text, override=override
    )


@app_app.command("list")
@guarded
def app_list(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """List registered apps."""
    emit(cli_context(ctx).admin().list_apps(), fmt, apps_text)


@app_app.command("show")
@guarded
def app_show(
    ctx: typer.Context, name: Annotated[str, typer.Argument()], fmt: FormatOpt = Format.text
) -> None:
    """Show one app."""
    emit(cli_context(ctx).admin().show_app(name), fmt, app_text)


@app_app.command("remove")
@guarded
def app_remove(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument()],
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
) -> None:
    """Unregister an app and remove the policies it owns."""
    apply_change(
        ctx, (RemoveApp(name=name),), dry_run=dry_run, reason=reason, fmt=Format.text, override=override
    )

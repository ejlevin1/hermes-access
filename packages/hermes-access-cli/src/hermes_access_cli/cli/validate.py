"""``validate config|policies|snapshot|manifest <path>``."""

import json
from pathlib import Path
from typing import Annotated, cast

import typer
from hermes_access_admin.domain.reports import ValidationReport
from hermes_access_admin.services.api import AdminApi
from hermes_access_admin.services.validator import (
    validate_manifest,
    validate_policies,
    validate_snapshot,
)
from hermes_access_client.domain.hermes_schema import merged_schema
from hermes_access_client.domain.manifest import Manifest
from hermes_access_client.domain.manifest_v2 import manifest_v1_view, parse_any_manifest
from hermes_access_client.domain.snapshot import PolicyText
from pydantic import TypeAdapter, ValidationError

from hermes_access_cli.adapters.config_files import inspect_config
from hermes_access_cli.adapters.files import read_document
from hermes_access_cli.cli.options import Format, FormatOpt
from hermes_access_cli.cli.render import emit, validation_text
from hermes_access_cli.cli.state import EXIT_ERROR, cli_context, guarded
from hermes_access_cli.domain.errors import InputError

validate_app = typer.Typer(no_args_is_help=True, help="Validate config, policies, snapshots and manifests.")

PathArg = Annotated[Path, typer.Argument(help="File to validate.")]
OfflineOpt = Annotated[bool, typer.Option("--offline", help="No store, no config needed.")]


def load_policies(path: Path) -> tuple[PolicyText, ...]:
    """A list of ``{id, text}`` (or a mapping with ``policies``/``default_policies``) from a file."""
    raw = read_document(path)
    if isinstance(raw, dict):
        mapping = cast("dict[str, object]", raw)
        raw = mapping.get("policies", mapping.get("default_policies"))
    try:
        return TypeAdapter(tuple[PolicyText, ...]).validate_python(raw)
    except ValidationError as exc:
        raise InputError(
            f"{path} is not a list of policies ({{id, text}}): {exc.errors()[0]['msg']}"
        ) from exc


def manifest_report(path: Path, admin: AdminApi | None) -> ValidationReport:
    """Delegate: validate a manifest offline (``admin`` None) or against the apps in the store."""
    manifest = manifest_v1_view(parse_any_manifest(read_document(path)))
    return validate_manifest(manifest, registered_manifests(admin, manifest))


def registered_manifests(admin: AdminApi | None, manifest: Manifest) -> tuple[Manifest, ...]:
    """Other apps' manifests from the store (none offline); the app being validated is replaced."""
    if admin is None:
        return ()
    others = (a for a in admin.list_apps() if a.name != manifest.app)
    return tuple(manifest_v1_view(parse_any_manifest(json.loads(a.manifest_json))) for a in others)


def finish(report: ValidationReport, fmt: Format) -> None:
    """Print ``report``; exit 1 when it has issues."""
    emit(report, fmt, validation_text)
    if not report.ok:
        raise typer.Exit(EXIT_ERROR)


@validate_app.command("config")
@guarded
def validate_config(
    ctx: typer.Context, path: PathArg, offline: OfflineOpt = False, fmt: FormatOpt = Format.text
) -> None:
    """Parse a config file and check its paths, writability and 0600 mode."""
    del offline  # config validation never needs the store
    loaded = cli_context(ctx).runtime.load_config(path)
    finish(inspect_config(loaded.path, loaded.settings), fmt)


@validate_app.command("policies")
@guarded
def validate_policy_file(path: PathArg, offline: OfflineOpt = False, fmt: FormatOpt = Format.text) -> None:
    """Type-check policies against the bundled Hermes schema."""
    del offline
    finish(validate_policies(load_policies(path), merged_schema()), fmt)


@validate_app.command("snapshot")
@guarded
def validate_snapshot_file(path: PathArg, offline: OfflineOpt = False, fmt: FormatOpt = Format.text) -> None:
    """Parse a published snapshot and compile it."""
    del offline
    finish(validate_snapshot(path), fmt)


@validate_app.command("manifest")
@guarded
def validate_manifest_file(
    ctx: typer.Context, path: PathArg, offline: OfflineOpt = False, fmt: FormatOpt = Format.text
) -> None:
    """Validate an app manifest (``--offline``: bundled schema only; else against the configured store)."""
    admin = None if offline else cli_context(ctx).admin()
    finish(manifest_report(path, admin), fmt)

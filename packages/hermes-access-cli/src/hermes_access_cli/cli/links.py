"""``link list|add|remove``: the landing links the portal shows."""

from typing import Annotated

import typer
from hermes_access_admin.domain.changes import RemoveLink, UpsertLink
from hermes_access_admin.domain.records import LinkRecord

from hermes_access_cli.cli.changes import apply_change
from hermes_access_cli.cli.options import DryRunOpt, Format, FormatOpt, OverrideOpt, ReasonOpt
from hermes_access_cli.cli.render import emit
from hermes_access_cli.cli.state import cli_context, guarded

link_app = typer.Typer(no_args_is_help=True, help="Manage landing links.")
LinkId = Annotated[str, typer.Argument(metavar="ID")]


def links_text(links: tuple[LinkRecord, ...]) -> str:
    """One link per line: id, owner, url."""
    return "\n".join(f"{x.id}\t{x.owner}\t{x.url}" for x in links) or "(none)"


def link_op(  # noqa: PLR0913 - one parameter per link field
    ident: str,
    *,
    title: str,
    url: str,
    icon: str | None,
    description: str,
    roles: list[str],
    position: int,
) -> UpsertLink:
    """Delegate: the ``UpsertLink`` of the options (admin-owned; ``roles`` empty = everyone)."""
    link = LinkRecord(
        id=ident,
        title=title,
        url=url,
        icon=icon,
        description=description,
        roles=tuple(roles),
        position=position,
    )
    return UpsertLink(link=link)


@link_app.command("list")
@guarded
def link_list(ctx: typer.Context, fmt: FormatOpt = Format.text) -> None:
    """List every landing link."""
    emit(cli_context(ctx).admin().list_links(), fmt, links_text)


@link_app.command("add")
@guarded
def link_add(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    ident: LinkId,
    title: Annotated[str, typer.Option("--title", help="Link title.")],
    url: Annotated[str, typer.Option("--url", help="Link URL.")],
    icon: Annotated[str | None, typer.Option("--icon", help="Icon name.")] = None,
    description: Annotated[str, typer.Option("--description", help="Short description.")] = "",
    roles: Annotated[
        list[str] | None, typer.Option("--role", help="Visible to this role; repeatable.")
    ] = None,
    position: Annotated[int, typer.Option("--position", help="Sort position.")] = 0,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Create or replace a link (no --role = visible to everyone)."""
    op = link_op(
        ident, title=title, url=url, icon=icon, description=description, roles=roles or [], position=position
    )
    apply_change(ctx, (op,), dry_run=dry_run, reason=reason, fmt=fmt, override=override)


@link_app.command("remove")
@guarded
def link_remove(  # noqa: PLR0913, PLR0917 - one parameter per CLI option
    ctx: typer.Context,
    ident: LinkId,
    dry_run: DryRunOpt = False,
    reason: ReasonOpt = "",
    override: OverrideOpt = None,
    fmt: FormatOpt = Format.text,
) -> None:
    """Delete a link."""
    apply_change(ctx, (RemoveLink(id=ident),), dry_run=dry_run, reason=reason, fmt=fmt, override=override)

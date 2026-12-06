"""Shared option types."""

from enum import StrEnum
from typing import Annotated

import typer


class Format(StrEnum):
    """Output format."""

    text = "text"
    json = "json"


FormatOpt = Annotated[Format, typer.Option("--format", help="Output format.")]
DryRunOpt = Annotated[bool, typer.Option("--dry-run", help="Report the impact; write nothing.")]
ReasonOpt = Annotated[str, typer.Option("--reason", help="Why (kept in the audit log).")]
OverrideOpt = Annotated[
    str | None,
    typer.Option(
        "--override-owner", help="Break-glass: change a row another owner manages; REASON is audited."
    ),
]

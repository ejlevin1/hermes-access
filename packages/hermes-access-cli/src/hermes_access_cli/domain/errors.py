"""Exception tree of the CLI package: every CLI-own error is a ``HermesAccessCliError``."""

from __future__ import annotations


class HermesAccessCliError(Exception):
    """Base of every error the CLI itself raises."""


class InputError(HermesAccessCliError):
    """The user's input (argument, option value or input file) is unusable: exit code 2."""

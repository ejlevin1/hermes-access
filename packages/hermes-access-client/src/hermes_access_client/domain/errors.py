"""Exception tree of the client package: every error the client raises is a ``HermesAccessError``."""

from __future__ import annotations


class HermesAccessError(Exception):
    """Base of every hermes-access client error."""


class ConfigError(HermesAccessError):
    """The access-control config file is missing, unreadable or invalid."""


class SnapshotError(HermesAccessError):
    """A published snapshot is unreadable, invalid or of a newer version than this client understands.

    The client keeps its last good snapshot and fails closed when this is raised for a new one.
    """


class ForbiddenEntityError(HermesAccessError):
    """A request carried an extra entity the calling app may not supply.

    Apps may only add entities of their own namespace and never ``Hermes::User``: user facts come only from
    the
    store and verified identity.
    """


class PolicyCompileError(HermesAccessError):
    """Policies, schema or entities of a snapshot could not be compiled by the policy engine."""


class ManifestError(HermesAccessError):
    """An app manifest is unreadable, invalid or of a newer version than this package understands."""

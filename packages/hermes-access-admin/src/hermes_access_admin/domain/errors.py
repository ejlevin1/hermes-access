"""Exception tree of the admin package: every admin error is an ``AccessAdminError``."""

from __future__ import annotations


class AccessAdminError(Exception):
    """Base of every hermes-access admin error."""


class StoreError(AccessAdminError):
    """The SQLite store is unreadable, locked or of an unknown schema version."""


class NotFoundError(AccessAdminError):
    """A named entity, policy or app does not exist."""


class ConflictError(AccessAdminError):
    """A change conflicts with the store (duplicate id, policy owned by another app, cycle in memberships)."""


class ValidationFailedError(AccessAdminError):
    """A change, manifest or policy does not validate (schema, Cedar type check, policy tests)."""


class PublishError(AccessAdminError):
    """A snapshot could not be built or written to a sink."""


class InventoryError(AccessAdminError):
    """The Hermes home could not be inventoried."""

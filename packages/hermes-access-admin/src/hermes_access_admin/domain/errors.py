"""Exception tree of the admin package: every admin error is an ``AccessAdminError``."""

from __future__ import annotations


class AccessAdminError(Exception):
    """Base of every hermes-access admin error."""


class StoreError(AccessAdminError):
    """The SQLite store is unreadable, locked or of an unknown schema version."""


class SchemaVersionError(StoreError):
    """The store was written by a newer hermes-access than this one: refuse to read or write it."""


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


class OwnershipError(AccessAdminError):
    """An op touches a row another owner manages (``app:<name>`` or ``sync:entra``) without an override."""

    def __init__(self, object: str, owner: str, op: str) -> None:
        super().__init__(f"{op}: {object} is owned by {owner!r}")
        self.object = object
        self.owner = owner
        self.op = op


class GenerationMovedError(ConflictError):
    """``apply`` was given an ``expected_generation`` the store has moved past (re-read, then retry)."""

    def __init__(self, expected: int, actual: int) -> None:
        super().__init__(f"store is at generation {actual}, not the expected {expected}")
        self.expected = expected
        self.actual = actual

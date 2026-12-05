"""Typed ids of the access model (``NewType`` so a role name is never passed where an email is expected)."""

from __future__ import annotations

from typing import NewType

UserId = NewType("UserId", str)
"""A user id: the lower-case email address."""

GroupId = NewType("GroupId", str)
"""A group id: the Entra object GUID, or ``local:<name>`` for a group defined in the store."""

RoleName = NewType("RoleName", str)
"""A role id: its name."""

ProfileId = NewType("ProfileId", str)
"""A profile id: the dir name under ``<hermes_home>/profiles``, plus ``default`` for the home itself."""

BoardId = NewType("BoardId", str)
"""A board id: the dir name under ``<hermes_home>/kanban/boards``."""

PolicyId = NewType("PolicyId", str)
"""A policy id as stored and published (never Cedar's positional ``policyN``)."""

AppName = NewType("AppName", str)
"""The name of a registered Hermes app (``example-app``)."""

Generation = NewType("Generation", int)
"""Monotonic number of a published snapshot; every write that is published bumps it."""

LOCAL_GROUP_PREFIX = "local:"


def user_id(email: str) -> UserId:
    """Return the canonical user id of ``email`` (stripped, lower-case)."""
    return UserId(email.strip().lower())

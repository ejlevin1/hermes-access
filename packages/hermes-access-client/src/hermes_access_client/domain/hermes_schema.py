"""The bundled ``Hermes::`` Cedar schema every snapshot merges app fragments into.

Notes for policy authors:

- Cedar sets use ``.contains()`` (``resource.tags.contains("home")``); ``in`` is entity hierarchy only.
- ``kind`` (``entra`` | ``local``) and ``risk`` (``none`` | ``host``) are strings in Cedar; the admin store
  validates the closed sets.
- ``User.attrs`` is a set of ``key=value`` strings for ABAC (``principal.attrs.contains("team=ops")``).
- App actions are NOT parented under ``Hermes::`` actions: an app checks the Hermes action (e.g.
  ``profile.view`` on the profile) and then its own action; see ``docs/spikes/cedar-namespaces.md``.
"""

from __future__ import annotations

from typing import Final

HERMES_SCHEMA_VERSION: Final = 1

HERMES_ACTIONS: Final = (
    "profile.view",
    "profile.chat.read",
    "profile.chat.write",
    "board.view",
    "board.act",
)

HERMES_SCHEMA: Final = """\
namespace Hermes {
  type Context = { client: String, app: String };

  entity Role in [Role] { description: String };
  entity Group in [Role] { kind: String, name: String };
  entity User in [Group, Role] { email: String, name?: String, attrs: Set<String> };
  entity Profile { tier: String, risk: String, tags: Set<String>, description: String };
  entity Board { tenant?: String, tags: Set<String> };

  action "profile.view", "profile.chat.read", "profile.chat.write"
    appliesTo { principal: [User], resource: [Profile], context: Context };
  action "board.view", "board.act"
    appliesTo { principal: [User], resource: [Board], context: Context };
}
"""


def merged_schema(fragments: tuple[str, ...] = ()) -> str:
    """Return the Hermes schema followed by the app schema fragments (Cedar merges namespaces by text)."""
    return "\n".join((HERMES_SCHEMA, *fragments))

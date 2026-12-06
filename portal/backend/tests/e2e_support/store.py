"""In-memory synthetic access store for the e2e fake gateway (alice admin, bob household, ``example-app``)."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Final

from hermes_access_client.domain.ids import user_id

Json = dict[str, Any]
SEEN: Final = "2026-01-01T00:00:00Z"
APP_OWNER: Final = "app:example-app"
ADMIN_ONLY: Final = "admin"


def _initial() -> Json:
    return {
        "generation": 1,
        "users": {
            "alice@example.com": {
                "name": "Alice Example",
                "state": "active",
                "roles": ["admin", "household", "example-app:operator"],
            },
            "bob@example.com": {"name": "Bob Example", "state": "active", "roles": ["household"]},
            "carol@example.com": {"name": "Carol Example", "state": "disabled", "roles": []},
            "erin@example.com": {"name": "Erin Example", "state": "active", "roles": []},
        },
        "roles": {
            "admin": {"description": "Runs the household", "parents": [], "owner": ADMIN_ONLY},
            "household": {"description": "Family members", "parents": [], "owner": ADMIN_ONLY},
            "example-app:operator": {
                "description": "Operates example-app",
                "parents": [],
                "owner": APP_OWNER,
            },
        },
        "groups": {
            "entra-family": {"kind": "entra", "name": "Family", "parents": [], "owner": "sync:entra"},
            "local-guests": {"kind": "local", "name": "Guests", "parents": [], "owner": ADMIN_ONLY},
        },
        "policies": {
            "example-app-operators": {
                "text": 'permit (principal in Hermes::Role::"example-app:operator", action, resource);',
                "owner": APP_OWNER,
                "enabled": True,
            },
            "household-main": {
                "text": 'permit (principal in Hermes::Role::"household", action == Hermes::Action::"read", '
                'resource == Hermes::Board::"main");',
                "owner": ADMIN_ONLY,
                "enabled": True,
            },
        },
        "apps": [{"name": "example-app", "namespace": "example-app", "manifest_v": 2}],
        "links": {
            "example-app": {
                "title": "Example app",
                "url": "https://app.example.com/",
                "icon": None,
                "description": "The example application",
                "roles": ["household"],
                "owner": APP_OWNER,
                "position": 0,
            },
            "ops-board": {
                "title": "Ops board",
                "url": "https://ops.example.com/",
                "icon": None,
                "description": "Operations",
                "roles": ["admin"],
                "owner": ADMIN_ONLY,
                "position": 1,
            },
        },
        "default_roles": ["household"],
        "audit": [
            {
                "at": "2026-01-02T10:00:00Z",
                "actor_kind": "cli",
                "actor_name": "alice",
                "via": None,
                "reason": "initial setup",
                "ops": ["assign_membership"],
                "generation": 1,
                "outcome": "applied",
            }
        ],
    }


class StoreError(Exception):
    """A refused change: carries the HTTP status and the API error code."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _ref(ref: Json) -> tuple[str, str]:
    return str(ref["type"]), str(ref["id"])


@dataclass
class Store:
    """The mutable world; ``reset`` restores the initial data."""

    data: Json = field(default_factory=_initial)

    def reset(self) -> None:
        self.data = _initial()

    @property
    def generation(self) -> int:
        return int(self.data["generation"])

    def bump(self) -> None:
        self.data["generation"] = self.generation + 1

    def provision(self, email: str) -> bool:
        """First visit: create an ``active`` user with no roles; ``True`` when it was created."""
        if email in self.data["users"]:
            return False
        self.data["users"][email] = {
            "name": None,
            "state": "active",
            "roles": list(self.data["default_roles"]),
        }
        return True

    # -- bodies --------------------------------------------------------------------------------
    def user_body(self, email: str) -> Json:
        u = self.data["users"][email]
        return {
            "email": email,
            "name": u["name"],
            "state": u["state"],
            "roles": sorted(u["roles"]),
            "groups": [],
            "first_seen": SEEN,
            "last_seen": SEEN,
            "defaults_applied_at": None,
            "owner": ADMIN_ONLY,
        }

    def my_apps(self, email: str) -> list[Json]:
        held = set(self.data["users"][email]["roles"])
        rows = sorted(self.data["links"].items(), key=lambda kv: kv[1]["position"])
        return [
            {
                "id": i,
                "title": link["title"],
                "url": link["url"],
                "icon": link["icon"],
                "description": link["description"],
            }
            for i, link in rows
            if not link["roles"] or held & set(link["roles"])
        ]

    def principals_for(self, email: str) -> set[str]:
        return set(self.data["users"].get(email, {"roles": []})["roles"])

    # -- policy view for impact ----------------------------------------------------------------
    def decisions(self) -> set[tuple[str, str, str, str]]:
        """(user, action, type, id) triples allowed today: ``read`` on board ``main`` via household,
        ``use`` on profile ``assistant`` via admin, plus operator access to ``example-app``."""
        out: set[tuple[str, str, str, str]] = set()
        enabled = {k for k, p in self.data["policies"].items() if p["enabled"]}
        for email, u in self.data["users"].items():
            if u["state"] == "disabled":
                continue
            roles = set(u["roles"])
            if "household-main" in enabled and "household" in roles:
                out.add((email, "read", "Hermes::Board", "main"))
            if "admin" in roles:
                out.add((email, "use", "Hermes::Profile", "assistant"))
            if "example-app-operators" in enabled and "example-app:operator" in roles:
                out.add((email, "use", "Hermes::Profile", "example-app"))
            for pid, p in self.data["policies"].items():
                if pid.startswith("grant-") and p["enabled"] and p.get("role") in roles:
                    out.add((email, p["action"], p["resource_type"], p["resource_id"]))
        return out

    def impact(self, before: set[tuple[str, str, str, str]], after: set[tuple[str, str, str, str]]) -> Json:
        def entries(rows: set[tuple[str, str, str, str]], was: bool) -> list[Json]:
            return [
                {
                    "principal": u,
                    "action": a,
                    "resource": {"type": t, "id": i},
                    "before": was,
                    "after": not was,
                }
                for u, a, t, i in sorted(rows)
            ]

        return {
            "gained": entries(after - before, False),
            "lost": entries(before - after, True),
            "evaluated": len(before | after),
        }

    # -- applying ops --------------------------------------------------------------------------
    def apply(self, ops: list[Json], *, dry_run: bool) -> tuple[Json, list[Json], list[Json]]:
        """Apply ``ops`` to a copy: (impact, validation issues, ownership issues); commit unless dry."""
        working = Store(copy.deepcopy(self.data))
        issues: list[Json] = []
        owned: list[Json] = []
        before = self.decisions()
        for op in ops:
            try:
                working._one(op)
            except StoreError as exc:
                row = {"code": exc.code, "message": exc.message, "subject": None}
                (owned if exc.code == "owned" else issues).append(row)
        impact = self.impact(before, working.decisions())
        if not dry_run and not issues and not owned:
            self.data = working.data
        return impact, issues, owned

    def _one(self, op: Json) -> None:
        handler = getattr(self, f"_op_{op['op']}", None)
        if handler is None:
            raise StoreError(422, "op_not_allowed", f"op {op['op']} is not allowed")
        handler(op)

    def _holder(self, ref: Json) -> tuple[Json, str]:
        kind, ident = _ref(ref)
        if kind == "Hermes::User":
            if ident not in self.data["users"]:
                raise StoreError(404, "not_found", f"unknown user {ident}")
            return self.data["users"][ident], "roles"
        if kind == "Hermes::Role":
            return self.data["roles"].setdefault(
                ident, {"description": "", "parents": [], "owner": ADMIN_ONLY}
            ), "parents"
        raise StoreError(422, "validation", f"unsupported member type {kind}")

    def _op_assign_membership(self, op: Json) -> None:
        holder, key = self._holder(op["member"])
        parent = op["parent"]["id"]
        if parent not in self.data["roles"]:
            raise StoreError(422, "unknown_role", f"unknown role {parent}")
        if parent not in holder[key]:
            holder[key] = [*holder[key], parent]

    def _op_remove_membership(self, op: Json) -> None:
        holder, key = self._holder(op["member"])
        parent = op["parent"]["id"]
        if self.data["roles"].get(parent, {}).get("owner", ADMIN_ONLY) != ADMIN_ONLY:
            raise StoreError(409, "owned", f"role {parent} is owned by example-app; change it in the app")
        holder[key] = [p for p in holder[key] if p != parent]

    def _op_upsert_entity(self, op: Json) -> None:
        kind, ident = _ref(op["entity"])
        if kind != "Hermes::Role":
            raise StoreError(422, "validation", "only roles can be upserted here")
        row = self.data["roles"].get(ident)
        if row is not None and row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"role {ident} is owned by example-app; change it in the app")
        attrs = op.get("attrs", {})
        self.data["roles"][ident] = {
            "description": str(attrs.get("description", row["description"] if row else "")),
            "parents": row["parents"] if row else [],
            "owner": ADMIN_ONLY,
        }

    def _op_remove_entity(self, op: Json) -> None:
        kind, ident = _ref(op["entity"])
        row = self.data["roles"].get(ident) if kind == "Hermes::Role" else None
        if row is None:
            raise StoreError(404, "not_found", f"unknown entity {ident}")
        if row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"role {ident} is owned by example-app; change it in the app")
        del self.data["roles"][ident]
        for u in self.data["users"].values():
            u["roles"] = [r for r in u["roles"] if r != ident]

    def _op_set_policy_enabled(self, op: Json) -> None:
        row = self.data["policies"].get(op["id"])
        if row is None:
            raise StoreError(404, "not_found", f"unknown policy {op['id']}")
        if row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"policy {op['id']} is owned by example-app")
        row["enabled"] = bool(op["enabled"])

    def _op_remove_policy(self, op: Json) -> None:
        row = self.data["policies"].get(op["id"])
        if row is None:
            raise StoreError(404, "not_found", f"unknown policy {op['id']}")
        if row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"policy {op['id']} is owned by example-app")
        del self.data["policies"][op["id"]]

    def _op_grant_policy(self, op: Json) -> None:
        principal = op["principal"]
        resource = op.get("resource")
        rid = resource["id"] if resource else "*"
        pid = op.get("id") or f"grant-{op['effect']}-{principal['id']}-{op['action']}-{rid}".replace(" ", "-")
        who = f'principal in {principal["type"]}::"{principal["id"]}"'
        text = f'{op["effect"]} ({who}, action == Hermes::Action::"{op["action"]}", resource);'
        self.data["policies"][pid] = {
            "text": text,
            "owner": ADMIN_ONLY,
            "enabled": True,
            "role": principal["id"] if op["effect"] == "permit" else None,
            "action": op["action"],
            "resource_type": op["resource_type"],
            "resource_id": rid,
        }

    def _op_provision_user(self, op: Json) -> None:
        email = user_id(op["email"])
        if email in self.data["users"]:
            raise StoreError(409, "conflict", f"{email} already exists")
        self.data["users"][email] = {"name": op.get("name"), "state": "invited", "roles": []}

    def _op_set_user_state(self, op: Json) -> None:
        email = user_id(op["email"])
        if email not in self.data["users"]:
            raise StoreError(404, "not_found", f"unknown user {email}")
        self.data["users"][email]["state"] = op["state"]

    def _op_set_default_roles(self, op: Json) -> None:
        unknown = [r for r in op["roles"] if r not in self.data["roles"]]
        if unknown:
            raise StoreError(422, "unknown_role", f"unknown role {unknown[0]}")
        self.data["default_roles"] = list(op["roles"])

    def _op_apply_default_roles_to_all(self, op: Json) -> None:
        del op
        for u in self.data["users"].values():
            if u["state"] != "disabled":
                u["roles"] = sorted({*u["roles"], *self.data["default_roles"]})

    def _op_upsert_link(self, op: Json) -> None:
        link = op["link"]
        row = self.data["links"].get(link["id"])
        if row is not None and row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"link {link['id']} is owned by example-app; change it in the app")
        self.data["links"][link["id"]] = {
            "title": link["title"],
            "url": link["url"],
            "icon": link.get("icon"),
            "description": link.get("description", ""),
            "roles": list(link.get("roles", [])),
            "owner": ADMIN_ONLY,
            "position": int(link.get("position", 0)),
        }

    def _op_remove_link(self, op: Json) -> None:
        row = self.data["links"].get(op["id"])
        if row is None:
            raise StoreError(404, "not_found", f"unknown link {op['id']}")
        if row["owner"] != ADMIN_ONLY:
            raise StoreError(409, "owned", f"link {op['id']} is owned by example-app; change it in the app")
        del self.data["links"][op["id"]]

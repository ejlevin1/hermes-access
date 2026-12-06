"""Test doubles of the API tests: a local RSA signer (JWKS + RS256 tokens) and a recording AdminApi."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from hermes_access_admin.domain.changes import Actor, ChangeSet
from hermes_access_admin.domain.errors import NotFoundError
from hermes_access_admin.domain.records import LinkRecord
from hermes_access_admin.domain.reports import (
    ChangeResult,
    CheckRequest,
    CheckResult,
    EntityRecord,
    ImpactReport,
    ProvisionResult,
    UserView,
)
from hermes_access_client.domain.refs import EntityRef

TEAM = "https://team.example.com"
PORTAL_AUD = "a" * 64
ADMIN_AUD = "b" * 64
NOW = 1_800_000_000.0


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@dataclass
class Signer:
    """A locally generated RSA key: its JWKS document and signed tokens."""

    kid: str = "key-1"
    key: rsa.RSAPrivateKey = field(
        default_factory=lambda: rsa.generate_private_key(public_exponent=65537, key_size=2048)
    )

    def jwks(self) -> bytes:
        numbers = self.key.public_key().public_numbers()
        n = numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big")
        e = numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big")
        return json.dumps({"keys": [{"kty": "RSA", "kid": self.kid, "n": b64(n), "e": b64(e)}]}).encode()

    def token(
        self,
        *,
        aud: str | list[str] = PORTAL_AUD,
        email: str | None = "Alice@Example.com",
        alg: str = "RS256",
        kid: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> str:
        drop = tuple((overrides or {}).get("drop", ()))
        claims: dict[str, Any] = {"iss": TEAM, "aud": aud, "exp": NOW + 600, "iat": NOW - 5, "nbf": NOW - 5}
        if email is not None:
            claims["email"] = email
        claims.update({k: v for k, v in (overrides or {}).items() if k != "drop"})
        for name in drop:
            claims.pop(name, None)
        header = {"alg": alg, "typ": "JWT", "kid": kid or self.kid}
        signing = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims).encode())}"
        if alg != "RS256":
            return f"{signing}.{b64(b'x' * 32)}"
        signature = self.key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
        return f"{signing}.{b64(signature)}"


@dataclass
class StubAdmin:
    """An ``AdminApi`` slice recording calls; ``raises`` maps a method name to the error it raises."""

    raises: dict[str, Exception] = field(default_factory=dict[str, Exception])
    state: str = "active"
    calls: list[tuple[str, Any]] = field(default_factory=list[tuple[str, Any]])
    generation_value: int = 7

    def _enter(self, name: str, payload: Any = None) -> None:
        self.calls.append((name, payload))
        if name in self.raises:
            raise self.raises[name]

    def provision(self, email: str, *, name: str | None, actor: Actor) -> ProvisionResult:
        self._enter("provision", (email, name, actor))
        view = UserView(email=email, state=self.state, name=name, roles=("member",))  # type: ignore[arg-type]
        return ProvisionResult(user=view, provisioned=True, generation=8)

    def visible_links(self, email: str) -> tuple[LinkRecord, ...]:
        self._enter("visible_links", email)
        return (LinkRecord(id="docs", title="Docs", url="https://docs.example.com"),)

    def user_view(self, email: str) -> UserView:
        self._enter("user_view", email)
        if email != "alice@example.com":
            raise NotFoundError(f"user {email}")
        return UserView(email=email, state="active")

    def list_users(self) -> tuple[UserView, ...]:
        self._enter("list_users")
        return (UserView(email="alice@example.com", state="active"),)

    def list_entities(self, kind: str) -> tuple[EntityRecord, ...]:
        self._enter("list_entities", kind)
        ref = EntityRef("Hermes::Role" if kind == "role" else "Hermes::Group", "member")
        return (EntityRecord(ref=ref, attrs={"description": "d", "kind": "local", "name": "member"}),)

    def default_roles(self) -> tuple[str, ...]:
        self._enter("default_roles")
        return ("member",)

    def generation(self) -> int:
        self._enter("generation")
        return self.generation_value

    def list_policies(self) -> tuple[()]:
        self._enter("list_policies")
        return ()

    def list_apps(self) -> tuple[()]:
        self._enter("list_apps")
        return ()

    def list_links(self) -> tuple[LinkRecord, ...]:
        self._enter("list_links")
        return (LinkRecord(id="docs", title="Docs", url="https://docs.example.com", roles=("member",)),)

    def audit(self, since: datetime | None, who: str | None) -> tuple[()]:
        self._enter("audit", (since, who))
        return ()

    def check(self, req: CheckRequest) -> CheckResult:
        self._enter("check", req)
        return CheckResult(allow=True, policy_ids=("p1",), generation=7)

    def apply(
        self,
        change: ChangeSet,
        *,
        dry_run: bool,
        actor: Actor,
        reason: str,
        expected_generation: int | None = None,
    ) -> ChangeResult:
        self._enter("apply", (change, dry_run, actor, reason, expected_generation))
        return ChangeResult(
            impact=ImpactReport(evaluated=2), tests=(), generation=None if dry_run else 9, applied=not dry_run
        )

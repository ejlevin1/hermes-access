"""``CfAccessVerifier`` over a locally generated RSA key (no network)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest
from hermes_access_client.domain.api_settings import CfAccessSettings
from hermes_access_plugin.adapters.cf_access_verifier import CfAccessVerifier
from hermes_access_plugin.api.errors import ApiError
from hermes_access_plugin.testing import FakeClock, FakeKeyFetcher

if TYPE_CHECKING:
    from hermes_access_plugin.api.fakes import Signer

TEAM = "https://team.example.com"
CERTS = f"{TEAM}/cdn-cgi/access/certs"
SETTINGS = CfAccessSettings(team_domain=TEAM, portal_aud="a" * 64, admin_aud="b" * 64)


def make(
    signer: Signer, *, keys: FakeKeyFetcher | None = None
) -> tuple[CfAccessVerifier, FakeKeyFetcher, FakeClock]:
    fetcher = keys or FakeKeyFetcher({CERTS: signer.jwks()})
    clock = FakeClock()
    return CfAccessVerifier(SETTINGS, keys=fetcher, clock=clock), fetcher, clock


def reject(verifier: CfAccessVerifier, token: str, *, admin: bool = False) -> ApiError:
    with pytest.raises(ApiError) as caught:
        verifier.verify(token, admin=admin)
    return caught.value


def test_valid_portal_and_admin_tokens(signer: Signer) -> None:
    verifier, _, _ = make(signer)
    portal = verifier.verify(signer.token(), admin=False)
    assert (portal.email, portal.aud_kind) == ("alice@example.com", "portal")
    admin = verifier.verify(signer.token(aud=["x", "b" * 64]), admin=True)
    assert admin.aud_kind == "admin"
    assert verifier.verify(signer.token(aud="b" * 64), admin=False).aud_kind == "admin"


def test_portal_aud_is_refused_on_admin_routes(signer: Signer) -> None:
    verifier, _, _ = make(signer)
    error = reject(verifier, signer.token(), admin=True)
    assert (error.status, error.code) == (403, "admin_required")


@pytest.mark.parametrize("alg", ["none", "HS256"])
def test_only_rs256_is_accepted(signer: Signer, alg: str) -> None:
    verifier, fetcher, _ = make(signer)
    error = reject(verifier, signer.token(alg=alg))
    assert (error.status, error.code) == (401, "jwt_invalid")
    assert fetcher.calls == []


def test_bad_signature(signer: Signer, other_signer: Signer) -> None:
    verifier, _, _ = make(signer)
    forged = other_signer.token(kid=signer.kid)
    assert reject(verifier, forged).code == "jwt_invalid"
    head, body, sig = signer.token().split(".")
    assert reject(verifier, f"{head}.{body}x.{sig}").code == "jwt_invalid"


def test_unknown_kid_with_fresh_cache_is_invalid_without_refetch(signer: Signer) -> None:
    verifier, fetcher, clock = make(signer)
    verifier.verify(signer.token(), admin=False)
    clock.advance(10)
    assert reject(verifier, signer.token(kid="rotated")).code == "jwt_invalid"
    assert len(fetcher.calls) == 1


def test_unknown_kid_with_stale_cache_refetches_once(signer: Signer, other_signer: Signer) -> None:
    verifier, fetcher, clock = make(signer)
    verifier.verify(signer.token(), admin=False)
    other = type(other_signer)(kid="rotated", key=other_signer.key)
    keys = [*json.loads(signer.jwks())["keys"], *json.loads(other.jwks())["keys"]]
    fetcher.bodies[CERTS] = json.dumps({"keys": keys}).encode()
    clock.advance(61)
    assert verifier.verify(other.token(), admin=False).email == "alice@example.com"
    assert len(fetcher.calls) == 2


def test_forged_kids_do_not_cause_a_fetch_storm(signer: Signer) -> None:
    verifier, fetcher, clock = make(signer)
    verifier.verify(signer.token(), admin=False)
    clock.advance(61)
    for _ in range(20):
        assert reject(verifier, signer.token(kid="nope")).code == "jwt_invalid"
    assert len(fetcher.calls) == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"iss": "https://evil.example.com"},
        {"aud": "c" * 64},
        {"aud": 5},
        {"exp": 1_800_000_000.0 - 61},
        {"nbf": 1_800_000_000.0 + 100},
        {"iat": 1_800_000_000.0 + 100},
        {"exp": "soon"},
        {"email": "a\nb@example.com"},
        {"email": "x" * 250 + "@example.com"},
    ],
)
def test_bad_claims_are_invalid(signer: Signer, overrides: dict[str, object]) -> None:
    verifier, _, _ = make(signer)
    assert reject(verifier, signer.token(overrides=overrides)).code == "jwt_invalid"


def test_missing_exp_or_email_is_invalid(signer: Signer) -> None:
    verifier, _, _ = make(signer)
    assert reject(verifier, signer.token(overrides={"drop": ("exp",)})).code == "jwt_invalid"
    assert reject(verifier, signer.token(email=None)).code == "jwt_invalid"


def test_expiry_leeway_is_sixty_seconds(signer: Signer) -> None:
    verifier, _, _ = make(signer)
    assert verifier.verify(signer.token(overrides={"exp": 1_800_000_000.0 - 30}), admin=False)


def test_oversize_and_malformed_tokens(signer: Signer) -> None:
    verifier, _, _ = make(signer)
    assert reject(verifier, "a" * 9000).code == "jwt_invalid"
    assert reject(verifier, "only.two").code == "jwt_invalid"
    assert reject(verifier, "!!.!!.!!").code == "jwt_invalid"


def test_unfetchable_keys_are_unavailable_not_invalid(signer: Signer) -> None:
    verifier, fetcher, clock = make(signer, keys=FakeKeyFetcher())
    error = reject(verifier, signer.token())
    assert (error.status, error.code) == (503, "auth_unavailable")
    reject(verifier, signer.token())
    assert len(fetcher.calls) == 1  # backoff: no fetch storm while the keys are down
    clock.advance(6)
    fetcher.bodies[CERTS] = signer.jwks()
    assert verifier.verify(signer.token(), admin=False).email == "alice@example.com"


def test_garbage_jwks_is_unavailable(signer: Signer) -> None:
    verifier, _, _ = make(signer, keys=FakeKeyFetcher({CERTS: b"<html>"}))
    assert reject(verifier, signer.token()).code == "auth_unavailable"


def test_cached_keys_survive_until_the_ttl(signer: Signer) -> None:
    verifier, fetcher, clock = make(signer)
    verifier.verify(signer.token(), admin=False)
    clock.advance(3000)
    verifier.verify(signer.token(overrides={"exp": clock.now() + 600}), admin=False)
    assert len(fetcher.calls) == 1
    clock.advance(700)
    verifier.verify(signer.token(overrides={"exp": clock.now() + 600}), admin=False)
    assert len(fetcher.calls) == 2

"""CloudflareJwtVerifier against the test signer's JWKS served by ``httpx.MockTransport``."""

from __future__ import annotations

import base64
import json
from datetime import timedelta

import httpx
import pytest
from fakes import FakeClock
from hermes_access_portal.adapters.cf_jwt import CloudflareAccessConfig, CloudflareJwtVerifier
from jwt_signer import ADMIN_AUD, PORTAL_AUD, TEAM_DOMAIN, JwtSigner, TokenSpec, b64url

CONFIG = CloudflareAccessConfig(team_domain=TEAM_DOMAIN, portal_aud=PORTAL_AUD, admin_aud=ADMIN_AUD)


class Certs:
    """Serves the JWKS and counts fetches."""

    def __init__(self, signer: JwtSigner) -> None:
        self.signer = signer
        self.fetches = 0
        self.fail = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/cdn-cgi/access/certs"
        self.fetches += 1
        if self.fail:
            return httpx.Response(500)
        return httpx.Response(200, content=self.signer.jwks_bytes())


def _verifier(
    certs: Certs, clock: FakeClock, config: CloudflareAccessConfig = CONFIG
) -> CloudflareJwtVerifier:
    client = httpx.AsyncClient(transport=httpx.MockTransport(certs.handler))
    return CloudflareJwtVerifier(config=config, client=client, clock=clock)


def _token(  # noqa: PLR0913 - one keyword per claim
    signer: JwtSigner,
    clock: FakeClock,
    *,
    aud: str = PORTAL_AUD,
    minutes: int = 60,
    email: str = "alice@example.com",
    issuer: str = TEAM_DOMAIN,
) -> str:
    return signer.token(
        TokenSpec(email=email, aud=aud, exp=clock.current + timedelta(minutes=minutes), issuer=issuer)
    )


@pytest.mark.anyio
@pytest.mark.parametrize(("aud", "kind"), [(PORTAL_AUD, "portal"), (ADMIN_AUD, "admin")])
async def test_cf_jwt_valid_token_gives_identity_for_either_aud(
    signer: JwtSigner, clock: FakeClock, aud: str, kind: str
) -> None:
    identity = await _verifier(Certs(signer), clock).verify(_token(signer, clock, aud=aud))

    assert identity is not None
    assert (identity.email, identity.aud) == ("alice@example.com", kind)
    assert identity.exp == clock.current + timedelta(minutes=60)


@pytest.mark.anyio
async def test_cf_jwt_rejects_expired_wrong_aud_wrong_issuer_and_missing_email(
    signer: JwtSigner, clock: FakeClock
) -> None:
    verifier = _verifier(Certs(signer), clock)

    assert await verifier.verify(_token(signer, clock, minutes=-1)) is None
    assert await verifier.verify(_token(signer, clock, aud="c" * 64)) is None
    assert await verifier.verify(_token(signer, clock, issuer="https://other.example.com")) is None
    assert await verifier.verify(_token(signer, clock, email="")) is None


@pytest.mark.anyio
async def test_cf_jwt_accepts_team_domain_with_trailing_slash_or_no_scheme(
    signer: JwtSigner, clock: FakeClock
) -> None:
    for team in (f"{TEAM_DOMAIN}/", TEAM_DOMAIN.removeprefix("https://")):
        config = CloudflareAccessConfig(team_domain=team, portal_aud=PORTAL_AUD, admin_aud=ADMIN_AUD)
        assert await _verifier(Certs(signer), clock, config).verify(_token(signer, clock)) is not None


@pytest.mark.anyio
async def test_cf_jwt_rejects_tampered_signature_other_key_and_non_rs256(
    signer: JwtSigner, clock: FakeClock
) -> None:
    verifier = _verifier(Certs(signer), clock)
    good = _token(signer, clock)
    head, claims, sig = good.split(".")
    forged_claims = b64url(
        json.dumps(
            {
                "aud": [PORTAL_AUD],
                "email": "mallory@example.com",
                "iss": TEAM_DOMAIN,
                "exp": int(clock.current.timestamp()) + 3600,
            }
        ).encode()
    )
    other = JwtSigner()
    none_header = b64url(json.dumps({"alg": "none", "kid": signer.kid}).encode())
    hs_header = b64url(json.dumps({"alg": "HS256", "kid": signer.kid}).encode())

    assert await verifier.verify(f"{head}.{forged_claims}.{sig}") is None
    assert await verifier.verify(_token(other, clock)) is None
    assert await verifier.verify(f"{none_header}.{claims}.") is None
    assert await verifier.verify(f"{hs_header}.{claims}.{sig}") is None
    assert await verifier.verify(good) is not None


@pytest.mark.anyio
@pytest.mark.parametrize("junk", ["", "a.b", "a.b.c.d", "....", "!!.!!.!!", "e30.e30.e30"])
async def test_cf_jwt_garbage_is_none(signer: JwtSigner, clock: FakeClock, junk: str) -> None:
    assert await _verifier(Certs(signer), clock).verify(junk) is None


@pytest.mark.anyio
async def test_cf_jwt_unconfigured_verifier_rejects_without_fetching(
    signer: JwtSigner, clock: FakeClock
) -> None:
    certs = Certs(signer)
    empty = CloudflareAccessConfig(team_domain="", portal_aud="", admin_aud="")

    assert await _verifier(certs, clock, empty).verify(_token(signer, clock)) is None
    assert certs.fetches == 0


@pytest.mark.anyio
async def test_cf_jwt_jwks_cached_for_an_hour_and_refetched_after(
    signer: JwtSigner, clock: FakeClock
) -> None:
    certs = Certs(signer)
    verifier = _verifier(certs, clock)

    await verifier.verify(_token(signer, clock))
    clock.advance(3599)
    await verifier.verify(_token(signer, clock))
    clock.advance(2)
    await verifier.verify(_token(signer, clock))

    assert certs.fetches == 2


@pytest.mark.anyio
async def test_cf_jwt_unknown_kid_refetches_at_most_once_a_minute(
    signer: JwtSigner, clock: FakeClock
) -> None:
    certs = Certs(signer)
    verifier = _verifier(certs, clock)
    rotated = JwtSigner(kid="rotated-key")
    await verifier.verify(_token(signer, clock))

    assert await verifier.verify(_token(rotated, clock)) is None
    assert await verifier.verify(_token(rotated, clock)) is None
    assert certs.fetches == 1
    clock.advance(61)
    certs.signer = rotated
    assert await verifier.verify(_token(rotated, clock)) is not None
    assert certs.fetches == 2


@pytest.mark.anyio
async def test_cf_jwt_jwks_failure_rejects_and_keeps_the_old_keys(
    signer: JwtSigner, clock: FakeClock
) -> None:
    certs = Certs(signer)
    verifier = _verifier(certs, clock)
    assert await verifier.verify(_token(signer, clock)) is not None
    certs.fail = True
    clock.advance(3601)

    assert await verifier.verify(_token(signer, clock)) is not None
    assert certs.fetches == 2


@pytest.mark.anyio
async def test_cf_jwt_fetch_error_without_keys_is_none(signer: JwtSigner, clock: FakeClock) -> None:
    certs = Certs(signer)
    certs.fail = True

    assert await _verifier(certs, clock).verify(_token(signer, clock)) is None


def test_cf_jwt_test_helpers_are_url_safe() -> None:
    assert base64.urlsafe_b64decode(b64url(b"\xff\xfe") + "==") == b"\xff\xfe"

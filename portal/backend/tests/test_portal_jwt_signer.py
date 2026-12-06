from __future__ import annotations

from datetime import UTC, datetime

from jwt_signer import ADMIN_AUD, PORTAL_AUD, TEAM_DOMAIN, JwtSigner, TokenSpec, b64url, verify_with_jwks

EXP = datetime(2026, 1, 1, 12, tzinfo=UTC)


def test_portal_signer_token_verifies_against_its_jwks(signer: JwtSigner) -> None:
    token = signer.token(TokenSpec(email="alice@example.com", aud=PORTAL_AUD, exp=EXP))

    claims = verify_with_jwks(token, signer.jwks())

    assert claims is not None
    assert claims["email"] == "alice@example.com"
    assert claims["aud"] == [PORTAL_AUD]
    assert claims["exp"] == int(EXP.timestamp())
    assert claims["iss"] == TEAM_DOMAIN


def test_portal_signer_chooses_the_admin_aud(signer: JwtSigner) -> None:
    token = signer.token(TokenSpec(email="bob@example.com", aud=ADMIN_AUD, exp=EXP))

    claims = verify_with_jwks(token, signer.jwks())

    assert claims is not None
    assert claims["aud"] == [ADMIN_AUD]


def test_portal_signer_tampered_payload_fails(signer: JwtSigner) -> None:
    head, _, sig = signer.token(TokenSpec(email="alice@example.com", aud=PORTAL_AUD, exp=EXP)).split(".")
    forged = b64url(b'{"email":"bob@example.com"}')

    assert verify_with_jwks(f"{head}.{forged}.{sig}", signer.jwks()) is None


def test_portal_signer_other_key_does_not_verify(signer: JwtSigner) -> None:
    other = JwtSigner()
    token = other.token(TokenSpec(email="alice@example.com", aud=PORTAL_AUD, exp=EXP))

    assert verify_with_jwks(token, signer.jwks()) is None


def test_portal_signer_unknown_kid_does_not_verify(signer: JwtSigner) -> None:
    token = signer.sign({"email": "alice@example.com"}, kid="other-kid")

    assert verify_with_jwks(token, signer.jwks()) is None


def test_portal_signer_jwks_shape(signer: JwtSigner) -> None:
    (jwk,) = signer.jwks()["keys"]

    assert {jwk["kty"], jwk["alg"], jwk["use"], jwk["kid"]} == {"RSA", "RS256", "sig", signer.kid}
    assert signer.jwks_bytes().startswith(b'{"keys"')

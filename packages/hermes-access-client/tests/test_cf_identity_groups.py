"""``CfAccessIdentityGroups`` with a fake fetch and a fake clock (no network)."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Mapping

import pytest
from hermes_access_client.adapters.cf_identity_groups import (
    FAILURE_TTL_S,
    MAX_BODY_BYTES,
    MAX_ENTRIES,
    SUCCESS_TTL_S,
    CfAccessIdentityGroups,
)
from hermes_access_client.adapters.memory import FakeClock
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.ports import IdentityFetchError

ACCESS_SUFFIX = ".cloudflare" + "access" + ".com"
TEAM = "https://example-team" + ACCESS_SUFFIX
GUID_A = "11111111-2222-3333-4444-555555555555"
GUID_B = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _jwt(n: int = 0) -> str:
    return f"aaa{n}.bbb.ccc"


class FakeFetch:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Mapping[str, str], float, int]] = []
        self.body: bytes | Exception = json.dumps({"groups": [{"id": GUID_A, "name": "Family"}]}).encode()

    def get(self, url: str, *, headers: Mapping[str, str], timeout_s: float, max_bytes: int) -> bytes:
        self.calls.append((url, headers, timeout_s, max_bytes))
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(1000.0)


@pytest.fixture
def fetch() -> FakeFetch:
    return FakeFetch()


@pytest.fixture
def source(fetch: FakeFetch, clock: FakeClock) -> CfAccessIdentityGroups:
    return CfAccessIdentityGroups(team_domain=TEAM, fetch=fetch, clock=clock)


def test_request_shape_and_known_groups(source: CfAccessIdentityGroups, fetch: FakeFetch) -> None:
    lookup = source.groups_for(_jwt(), 5000.0)
    assert lookup.ok
    assert lookup.groups == {GUID_A}
    [(url, headers, timeout, cap)] = fetch.calls
    assert url == TEAM + "/cdn-cgi/access/get-identity"
    assert headers == {"Cookie": f"CF_Authorization={_jwt()}", "Accept": "application/json"}
    assert (timeout, cap) == (5.0, MAX_BODY_BYTES)
    assert cap == 256 * 1024


@pytest.mark.parametrize("token", ["", "not a jwt", "a.b", "a.b.c.d", "a. b.c", "a.b.c\n"])
def test_non_jwt_is_unknown_without_a_request(
    source: CfAccessIdentityGroups, fetch: FakeFetch, token: str
) -> None:
    assert not source.groups_for(token, 5000.0).ok
    assert fetch.calls == []


@pytest.mark.parametrize(
    "domain",
    [
        "http://x" + ACCESS_SUFFIX,
        "https://x.example.com",
        "https://x" + ACCESS_SUFFIX + "/",
        "https://X" + ACCESS_SUFFIX,
    ],
)
def test_bad_team_domain_is_a_config_error(domain: str, fetch: FakeFetch, clock: FakeClock) -> None:
    with pytest.raises(ConfigError):
        CfAccessIdentityGroups(team_domain=domain, fetch=fetch, clock=clock)


def test_guid_filter_lowercases_dedupes_and_caps(source: CfAccessIdentityGroups, fetch: FakeFetch) -> None:
    many = [{"id": f"{i:08x}-0000-0000-0000-000000000000"} for i in range(250)]
    fetch.body = json.dumps(
        {"groups": [{"id": GUID_B.upper()}, {"id": GUID_B}, {"id": "not-a-guid"}, {"name": "x"}, 5, *many]}
    ).encode()
    lookup = source.groups_for(_jwt(), 5000.0)
    assert lookup.ok
    assert GUID_B in lookup.groups
    assert "not-a-guid" not in lookup.groups
    assert len(lookup.groups) == 200


def test_known_empty_is_distinct_from_unknown(source: CfAccessIdentityGroups, fetch: FakeFetch) -> None:
    fetch.body = b"{}"
    empty = source.groups_for(_jwt(), 5000.0)
    assert empty.ok
    assert empty.groups == frozenset()
    assert empty.groups_or_unknown == frozenset()
    fetch.body = IdentityFetchError("down")
    unknown = source.groups_for(_jwt(1), 5000.0)
    assert not unknown.ok
    assert unknown.groups_or_unknown is None
    assert unknown.error


def test_success_is_cached_for_600s(
    source: CfAccessIdentityGroups, fetch: FakeFetch, clock: FakeClock
) -> None:
    source.groups_for(_jwt(), 10_000.0)
    clock.advance(SUCCESS_TTL_S - 1)
    source.groups_for(_jwt(), 10_000.0)
    assert len(fetch.calls) == 1
    clock.advance(2)
    source.groups_for(_jwt(), 10_000.0)
    assert len(fetch.calls) == 2


def test_failure_is_cached_for_30s(
    source: CfAccessIdentityGroups, fetch: FakeFetch, clock: FakeClock
) -> None:
    fetch.body = IdentityFetchError("down")
    assert not source.groups_for(_jwt(), 10_000.0).ok
    clock.advance(FAILURE_TTL_S - 1)
    assert not source.groups_for(_jwt(), 10_000.0).ok
    assert len(fetch.calls) == 1
    clock.advance(2)
    fetch.body = json.dumps({"groups": []}).encode()
    assert source.groups_for(_jwt(), 10_000.0).ok
    assert len(fetch.calls) == 2


def test_token_exp_is_a_ceiling_on_the_ttl(
    source: CfAccessIdentityGroups, fetch: FakeFetch, clock: FakeClock
) -> None:
    source.groups_for(_jwt(), clock.now() + 60)
    clock.advance(59)
    source.groups_for(_jwt(), clock.now() + 1)
    assert len(fetch.calls) == 1
    clock.advance(2)
    assert not source.groups_for(_jwt(), clock.now() - 1).ok  # expired token: unknown, no request
    assert len(fetch.calls) == 1


@pytest.mark.parametrize(
    "body",
    [b"not json", b"[]", b'{"groups": "x"}', b'{"groups": {"id": "x"}}'],
)
def test_malformed_identity_is_unknown(source: CfAccessIdentityGroups, fetch: FakeFetch, body: bytes) -> None:
    fetch.body = body
    assert not source.groups_for(_jwt(), 5000.0).ok


def test_never_raises(source: CfAccessIdentityGroups, fetch: FakeFetch) -> None:
    fetch.body = RuntimeError("boom")
    lookup = source.groups_for(_jwt(), 5000.0)
    assert not lookup.ok
    assert "RuntimeError" in (lookup.error or "")


def test_cache_is_bounded_and_evicts_soonest_expiring(
    source: CfAccessIdentityGroups, fetch: FakeFetch, clock: FakeClock
) -> None:
    for i in range(MAX_ENTRIES):
        source.groups_for(_jwt(i), 100_000.0 + i)  # token 0 expires soonest
    assert len(fetch.calls) == MAX_ENTRIES
    source.groups_for(_jwt(MAX_ENTRIES), 200_000.0)
    source.groups_for(_jwt(1), 100_001.0)  # still cached
    assert len(fetch.calls) == MAX_ENTRIES + 1
    source.groups_for(_jwt(0), 100_000.0)  # evicted: fetched again
    assert len(fetch.calls) == MAX_ENTRIES + 2


def test_expired_entries_are_swept_before_evicting(
    source: CfAccessIdentityGroups, fetch: FakeFetch, clock: FakeClock
) -> None:
    for i in range(MAX_ENTRIES):
        source.groups_for(_jwt(i), 1000.0 + 10 + i if i < 100 else 100_000.0)
    clock.advance(200)  # the first 100 are gone (exp ceiling), the rest still valid
    source.groups_for(_jwt(900), 100_000.0)
    source.groups_for(_jwt(200), 100_000.0)  # survived the sweep
    assert len(fetch.calls) == MAX_ENTRIES + 1


def test_token_is_never_logged_or_kept(
    source: CfAccessIdentityGroups, fetch: FakeFetch, caplog: pytest.LogCaptureFixture
) -> None:
    token = "secretpart.secretpart.secretpart"
    fetch.body = RuntimeError(token)
    with caplog.at_level(logging.DEBUG):
        lookup = source.groups_for(token, 5000.0)
    assert token not in (lookup.error or "")
    assert token not in caplog.text
    fetch.body = IdentityFetchError("down")
    source.groups_for(token + "x", 5000.0)
    assert hashlib.sha256((token + "x").encode()).hexdigest() in source._cache  # pyright: ignore[reportPrivateUsage]
    assert token + "x" not in source._cache  # pyright: ignore[reportPrivateUsage]


def test_error_body_is_unknown_not_empty(source: CfAccessIdentityGroups, fetch: FakeFetch) -> None:
    fetch.body = b'{"err": "no identity"}'
    lookup = source.groups_for(_jwt(), 5000.0)
    assert not lookup.ok
    assert lookup.groups_or_unknown is None

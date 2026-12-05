from __future__ import annotations

from pathlib import Path

import pytest
from hermes_access_client.domain.errors import ConfigError
from hermes_access_client.domain.resolve import ConfigLookup, choose_config, config_candidates, expand_path

PWD_HOME = Path("/pwd/home")
REAL_HOME = "/real/home"
NAME = ".hermes/hermes-access-control.yaml"


def test_explicit_path_wins_over_everything() -> None:
    lookup = ConfigLookup(
        explicit=Path("/x/c.yaml"), env_config="/env/c.yaml", real_home=REAL_HOME, pwd_home=PWD_HOME
    )
    assert config_candidates(lookup) == (Path("/x/c.yaml"),)


def test_env_config_wins_over_homes_and_expands_tilde() -> None:
    lookup = ConfigLookup(env_config="~/c.yaml", real_home=REAL_HOME, pwd_home=PWD_HOME)
    assert config_candidates(lookup) == (Path(REAL_HOME) / "c.yaml",)


def test_real_home_then_pwd_home() -> None:
    lookup = ConfigLookup(real_home=REAL_HOME, pwd_home=PWD_HOME)
    assert config_candidates(lookup) == (Path(REAL_HOME) / NAME, PWD_HOME / NAME)


def test_only_pwd_home_without_real_home() -> None:
    assert config_candidates(ConfigLookup(pwd_home=PWD_HOME)) == (PWD_HOME / NAME,)


def test_same_home_is_listed_once() -> None:
    lookup = ConfigLookup(real_home=str(PWD_HOME), pwd_home=PWD_HOME)
    assert config_candidates(lookup) == (PWD_HOME / NAME,)


def test_choose_config_returns_first_existing() -> None:
    lookup = ConfigLookup(real_home=REAL_HOME, pwd_home=PWD_HOME)
    assert choose_config(lookup, lambda p: p == PWD_HOME / NAME) == PWD_HOME / NAME
    assert choose_config(lookup, lambda _p: True) == Path(REAL_HOME) / NAME


def test_choose_config_names_every_candidate_when_missing() -> None:
    lookup = ConfigLookup(real_home=REAL_HOME, pwd_home=PWD_HOME)
    with pytest.raises(ConfigError, match=r"real/home.*pwd/home"):
        choose_config(lookup, lambda _p: False)


def test_explicit_missing_file_is_not_replaced_by_defaults() -> None:
    lookup = ConfigLookup(explicit=Path("/nope.yaml"), pwd_home=PWD_HOME)
    with pytest.raises(ConfigError, match=r"nope\.yaml"):
        choose_config(lookup, lambda p: p == PWD_HOME / NAME)


def test_home_prefers_real_home() -> None:
    assert ConfigLookup(real_home=REAL_HOME, pwd_home=PWD_HOME).home == Path(REAL_HOME)
    assert ConfigLookup(pwd_home=PWD_HOME).home == PWD_HOME


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("~", "/h"), ("~/a/b", "/h/a/b"), ("/abs/x", "/abs/x"), ("rel/x", "/base/rel/x"), ("./x", "/base/x")],
)
def test_expand_path(raw: str, expected: str) -> None:
    assert expand_path(raw, base_dir=Path("/base"), home=Path("/h")) == Path(expected)

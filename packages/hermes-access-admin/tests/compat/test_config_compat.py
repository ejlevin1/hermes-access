"""The access config accepted by the published client 0.1.1 is accepted here and vice versa."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from hermes_access_client.adapters.yaml_config import YamlConfigSource
from hermes_access_client.domain.errors import HermesAccessError
from hermes_access_client.domain.settings import parse_settings

if TYPE_CHECKING:
    from conftest import PublishedClient

pytestmark = pytest.mark.compat

REPO = Path(__file__).resolve().parents[4]
EXAMPLE = REPO / "examples" / "hermes-access-control.example.yaml"
PROBE = Path(__file__).with_name("probe_010.py")


def test_example_config_cross_parses_between_this_code_and_client_0_1_1(
    published_client: PublishedClient, tmp_path: Path
) -> None:
    ours = YamlConfigSource(home=tmp_path).load(EXAMPLE)
    dump = tmp_path / "ours.json"
    dump.write_text(ours.model_dump_json())  # what this code read, handed to 0.1.1's parser
    theirs = json.loads(published_client.run(str(PROBE), "config", str(EXAMPLE), str(dump)))
    assert theirs["other"] == json.loads(ours.model_dump_json())  # 0.1.1 accepts our settings unchanged
    assert theirs["yaml"]["v"] == 1  # 0.1.1 accepts the example file
    assert parse_settings(theirs["yaml"]).tools == ours.tools  # and we accept what 0.1.1 read from it
    assert parse_settings(theirs["yaml"]).audit == ours.audit


def test_api_settings_do_not_live_in_the_access_config(published_client: PublishedClient) -> None:
    """Both sides reject an ``api`` key: the API settings stay in their own file."""
    theirs = json.loads(published_client.run(str(PROBE), "unknown-key"))
    assert theirs == {"rejected": True}
    with pytest.raises(HermesAccessError):
        parse_settings({"v": 1, "api": {"enabled": True}})

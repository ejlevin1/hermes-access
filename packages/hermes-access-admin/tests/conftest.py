from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from hermes_access_client.domain.manifest import Manifest, parse_manifest

APP_SCHEMA = (
    "namespace ExampleApp {\n"
    '  action "feature.use" appliesTo { principal: [Hermes::User], resource: [Hermes::Profile],'
    " context: Hermes::Context };\n}\n"
)
FEATURE_POLICY = (
    'permit(principal in Hermes::Role::"family", action == ExampleApp::Action::"feature.use", '
    "resource is Hermes::Profile);"
)


def _make_manifest(*, tests: list[dict[str, object]] | None = None, schema: str = APP_SCHEMA) -> Manifest:
    return parse_manifest(
        {
            "app": "example-app",
            "namespace": "ExampleApp",
            "schema": schema,
            "default_policies": [{"id": "example-feature", "text": FEATURE_POLICY}],
            "tests": tests or [],
        }
    )


def _feature_test(name: str, principal: str, expect: str) -> dict[str, object]:
    return {
        "name": name,
        "principal": principal,
        "action": 'ExampleApp::Action::"feature.use"',
        "resource": 'Hermes::Profile::"assistant"',
        "expect": expect,
    }


@pytest.fixture
def make_manifest() -> Callable[..., Manifest]:
    return _make_manifest


@pytest.fixture
def feature_test() -> Callable[[str, str, str], dict[str, object]]:
    return _feature_test


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A Hermes-like tree: profiles assistant + household, board main, and a default profile."""
    root = tmp_path / "hermes-home"
    for sub in ("profiles/assistant", "profiles/household", "kanban/boards/main"):
        (root / sub).mkdir(parents=True)
    (root / "config.yaml").write_text("model: example\n")
    return root

"""tools/devx_tests.py: key -> node id, routing, skip ids and the managed-tests deny patterns."""

import importlib.util
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
RED = 3


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("devx_tests", REPO / "tools" / "devx_tests.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["devx_tests"] = module
    spec.loader.exec_module(module)
    return module


dt = _load()


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    for rel in (
        "packages/hermes-access-client/tests/test_x.py",
        "plugin/tests/test_p.py",
        "tools/tests/test_portal.py",
    ):
        path = tmp_path / rel
        path.parent.mkdir(parents=True)
        path.write_text("", encoding="utf-8")
    return tmp_path


def _arg(tree: Path, key: str) -> tuple[str, str] | None:
    node = dt.key_to_node(tree, key)
    return None if node is None else (node.run, node.arg)


def test_junit_classname_maps_to_root_path(tree: Path) -> None:
    key = "packages.hermes-access-client.tests.test_x > test_y[a/b]"
    assert _arg(tree, key) == ("root", "packages/hermes-access-client/tests/test_x.py::test_y[a/b]")


def test_junit_classname_with_class(tree: Path) -> None:
    key = "plugin.tests.test_p.TestC > test_y"
    assert _arg(tree, key) == ("root", "plugin/tests/test_p.py::TestC::test_y")


def test_junit_classname_routes_tools_run(tree: Path) -> None:
    assert _arg(tree, "tools.tests.test_portal.TestA > test_y") == (
        "tools",
        "tools/tests/test_portal.py::TestA::test_y",
    )


@pytest.mark.parametrize("suite", ["tools/tests/test_portal.py", "tests/test_portal.py"])
def test_pytest_summary_forms_route_tools_run(tree: Path, suite: str) -> None:
    node = dt.key_to_node(tree, f"{suite} > test_y")
    assert node is not None
    assert (node.run, node.arg, node.deselect) == (
        "tools",
        "tools/tests/test_portal.py::test_y",
        "tests/test_portal.py::test_y",
    )


def test_pytest_summary_form_root(tree: Path) -> None:
    assert _arg(tree, "plugin/tests/test_p.py > test_y") == ("root", "plugin/tests/test_p.py::test_y")


def test_first_separator_splits(tree: Path) -> None:
    assert _arg(tree, "plugin/tests/test_p.py > test_y[a > b]") == (
        "root",
        "plugin/tests/test_p.py::test_y[a > b]",
    )


@pytest.mark.parametrize("key", ["test_bare", "nope.test_z > test_y", "gone/test_z.py > test_y"])
def test_unmappable_keys(tree: Path, key: str) -> None:
    assert dt.key_to_node(tree, key) is None


def test_select_ids_routes_and_names_unmapped(tree: Path) -> None:
    chosen = dt.select_ids(tree, ["plugin.tests.test_p > a", "tests/test_portal.py > b", "bare"])
    assert chosen.args == {"root": ["plugin/tests/test_p.py::a"], "tools": ["tools/tests/test_portal.py::b"]}
    assert chosen.unmapped == ["bare"]


def test_select_packages_routes_by_path(tree: Path) -> None:
    chosen = dt.select_packages(tree, ["plugin/tests", "tools/tests/", "missing"])
    assert chosen.args == {"root": ["plugin/tests"], "tools": ["tools/tests"]}
    assert chosen.unmapped == ["missing"]


def test_skip_ids_parsing() -> None:
    raw = "a > b\n\n  c.d > e  \n+12 more\n"
    assert dt.parse_skip_ids(raw) == ["a > b", "c.d > e"]


def test_skips_deselect_in_their_run(tree: Path) -> None:
    chosen = dt.select_all()
    dt.apply_skips(tree, chosen, ["plugin.tests.test_p > a", "tests/test_portal.py > b", "bare"])
    assert chosen.deselect == {"root": ["plugin/tests/test_p.py::a"], "tools": ["tests/test_portal.py::b"]}
    assert chosen.unmapped == ["bare"]
    assert dt.command_for("root", [], chosen.deselect["root"])[-1] == "--deselect=plugin/tests/test_p.py::a"
    assert "tools/tests" in dt.command_for("tools", [], [])


def test_run_without_selection_is_not_started(tree: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[list[str]] = []

    def fake(cmd: list[str], **_: object) -> object:
        started.append(cmd)
        return type("Done", (), {"returncode": RED if cmd[0] == "pytest" else 0})()

    monkeypatch.setattr(dt.subprocess, "run", fake)
    chosen = dt.select_ids(tree, ["tests/test_portal.py > b"])
    assert dt.execute(tree, chosen, {}) == 0
    assert [cmd[0] for cmd in started] == ["uv"]
    assert dt.execute(tree, dt.select_all(), {}) == RED
    assert [cmd[0] for cmd in started] == ["uv", "pytest", "uv"]


def _deny() -> list[re.Pattern[str]]:
    config = yaml.safe_load((REPO / ".devx" / "config.yaml").read_text(encoding="utf-8"))
    managed = config["policy"]["tests"]["managed"]
    assert managed["steps"] == ["unit"]
    return [re.compile(item) for item in managed["deny"]]


def _denied(line: str) -> bool:
    return any(pattern.search(line) for pattern in _deny())


@pytest.mark.parametrize(
    "line",
    [
        "python3 tools/devx_tests.py --all",
        "tools/devx_tests.py --ids a",
        "./tools/devx_tests.py --match x",
        "UV_OFFLINE=1 python3 tools/devx_tests.py --all",
        "uv run python tools/devx_tests.py --all",
        "pytest",
        "pytest -q",
        "pytest -q -m not perf",
        "pytest -q --junitxml=reports/junit.xml",
        "uv run pytest -q",
        "uv run --project tools pytest -q",
        "python -m pytest",
        "python3 -m pytest -q -x",
        "uv run python -m pytest -q",
        "UV_OFFLINE=1 pytest -q",
        "/usr/bin/pytest",
    ],
)
def test_deny_whole_suite_and_wrapper(line: str) -> None:
    assert _denied(line)


@pytest.mark.parametrize(
    "line",
    [
        "pytest tools/tests/test_devx_tests.py",
        "pytest -q plugin/tests/test_p.py::test_a",
        "pytest -k test_a",
        "pytest -q -k test_a and not b",
        "pytest packages/hermes-access-client/tests",
        "uv run --project tools pytest -q tools/tests/test_portal.py",
        "python -m pytest plugin/tests",
        "uv run pytest -k foo",
        "cat tools/devx_tests.py",
        "ruff check tools/devx_tests.py",
        "git status",
    ],
)
def test_allow_targeted_pytest(line: str) -> None:
    assert not _denied(line)

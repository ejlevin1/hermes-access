"""release-check against fake dist directories."""

from pathlib import Path

import pytest
from hac_tools.cli import app
from hac_tools.release import PUBLISHED, ReleaseRequest, check_release, specifier_admits
from typer.testing import CliRunner

DEP = "hermes-access-admin>=0.1.0,<0.2.0"


def make_dist(root: Path, version: str, *, skip: str = "", extra: tuple[str, ...] = ()) -> Path:
    dist = root / "dist"
    dist.mkdir()
    names = [n for p in PUBLISHED for n in (f"{p}-{version}.tar.gz", f"{p}-{version}-py3-none-any.whl")]
    for name in [*(n for n in names if n != skip), *extra]:
        (dist / name).write_text("x")
    return dist


def make_plugin(root: Path, version: str = "0.1.0", dep: str = DEP) -> Path:
    path = root / "plugin.yaml"
    path.write_text(f"name: hermes-access\nversion: {version}\npython_dependencies:\n  - {dep}\n")
    return path


def run(tmp_path: Path, tag: str = "v0.1.0", **plugin: str) -> list[str]:
    plugin_yaml = make_plugin(tmp_path, **plugin)
    return check_release(ReleaseRequest(tag=tag, dist=tmp_path / "dist", plugin_yaml=plugin_yaml))


def test_consistent_release_has_no_problems(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert run(tmp_path) == []


def test_prerelease_tag_is_accepted(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0rc1")
    assert run(tmp_path, "v0.1.0rc1", version="0.1.0rc1", dep="hermes-access-admin>=0.1.0rc1,<0.2.0") == []


@pytest.mark.parametrize("tag", ["0.1.0", "v0.1", "v0.1.0.dev1", "v1.0.0-rc1", "vX.Y.Z"])
def test_bad_tag_is_rejected(tmp_path: Path, tag: str) -> None:
    make_dist(tmp_path, "0.1.0")
    assert "does not match" in run(tmp_path, tag)[0]


def test_dev_version_dist_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.0.1.dev10+unknown.g64b7b86")
    problems = run(tmp_path)
    assert any("missing hermes_access_cli-0.1.0.tar.gz" in p for p in problems)
    assert any("unexpected file" in p and "dev10" in p for p in problems)


def test_missing_wheel_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0", skip="hermes_access_admin-0.1.0-py3-none-any.whl")
    assert run(tmp_path) == ["dist: missing hermes_access_admin-0.1.0-py3-none-any.whl"]


def test_private_plugin_dist_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0", extra=("hermes_access_plugin-0.1.0.tar.gz",))
    assert "unexpected file hermes_access_plugin-0.1.0.tar.gz" in run(tmp_path)[0]


def test_missing_dist_dir_fails(tmp_path: Path) -> None:
    assert run(tmp_path)[0].startswith("dist:")


def test_plugin_version_mismatch_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert "!= tag version" in run(tmp_path, version="0.2.0")[0]


def test_plugin_bound_not_admitting_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert "does not admit" in run(tmp_path, dep="hermes-access-admin>=0.2.0")[0]


def test_plugin_without_admin_requirement_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert "no hermes-access-admin" in run(tmp_path, dep="other>=1.0.0")[0]


def test_missing_plugin_yaml_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    request = ReleaseRequest(tag="v0.1.0", dist=tmp_path / "dist", plugin_yaml=tmp_path / "nope.yaml")
    assert "not found" in check_release(request)[0]


@pytest.mark.parametrize(
    ("spec", "version", "admits"),
    [
        (">=0.1,<0.2", "0.1.0", False),  # bounds must be full X.Y.Z
        (">=0.1.0,<0.2.0", "0.1.5", True),
        (">=0.1.0", "0.1.0rc1", False),
        ("", "0.1.0", True),
        ("==0.1.0", "0.1.0", True),
        (">=0.1.0,<0.2.0", "0.2.0", False),
    ],
)
def test_specifier_admits(spec: str, version: str, admits: bool) -> None:
    assert specifier_admits(spec, version) is admits


def test_cli_exit_codes(tmp_path: Path) -> None:
    dist = make_dist(tmp_path, "0.1.0")
    plugin = make_plugin(tmp_path)
    args = ["release-check", "--tag", "v0.1.0", "--dist", str(dist), "--plugin-yaml", str(plugin)]
    assert CliRunner().invoke(app, args).exit_code == 0
    (dist / "stray.txt").write_text("x")
    assert CliRunner().invoke(app, args).exit_code == 1


def test_bound_without_patch_admits_the_release(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert run(tmp_path, dep="hermes-access-admin>=0.1,<0.2") == []
    assert specifier_admits(">=0.1,<0.2", "0.1.0")
    assert not specifier_admits(">=0.1,<0.2", "0.2.0")


def test_dotfiles_in_dist_are_ignored(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0", extra=(".gitignore",))
    assert run(tmp_path) == []

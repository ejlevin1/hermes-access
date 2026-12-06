"""release-check against fake dist directories."""

import json
import re
from pathlib import Path

import pytest
from hac_tools.cli import app
from hac_tools.release import PUBLISHED, ReleaseRequest, check_release, specifier_admits
from typer.testing import CliRunner

DEP = "hermes-access-admin==0.1.0"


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
    assert run(tmp_path, "v0.1.0rc1", version="0.1.0rc1", dep="hermes-access-admin==0.1.0rc1") == []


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
    assert "is not an exact ==0.1.0 pin" in run(tmp_path, dep="hermes-access-admin>=0.2.0")[0]


def test_plugin_range_admitting_tag_still_fails(tmp_path: Path) -> None:
    """A range lets a stale lock keep an older admin/client (the v0.1.3 gateway outage): exact pins only."""
    make_dist(tmp_path, "0.1.0")
    assert run(tmp_path, dep="hermes-access-admin>=0.1.0,<0.2.0") == [
        "plugin: python_dependencies 'hermes-access-admin>=0.1.0,<0.2.0' is not an exact ==0.1.0 pin"
    ]


def test_plugin_unpinned_client_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    plugin_yaml = tmp_path / "plugin.yaml"
    plugin_yaml.write_text(
        "name: hermes-access\nversion: 0.1.0\npython_dependencies:\n"
        "  - hermes-access-admin==0.1.0\n  - hermes-access-client\n"
    )
    request = ReleaseRequest(tag="v0.1.0", dist=tmp_path / "dist", plugin_yaml=plugin_yaml)
    assert check_release(request) == [
        "plugin: python_dependencies 'hermes-access-client' is not an exact ==0.1.0 pin"
    ]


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


def test_dotfiles_in_dist_are_ignored(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0", extra=(".gitignore",))
    assert run(tmp_path) == []


def test_exact_pin_equal_to_tag_is_accepted(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.1")
    assert run(tmp_path, "v0.1.1", version="0.1.1", dep="hermes-access-admin==0.1.1") == []


def test_exact_pin_other_than_tag_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.2")
    problems = run(tmp_path, "v0.1.2", version="0.1.2", dep="hermes-access-admin==0.1.1")
    assert "is not an exact ==0.1.2 pin" in problems[0]


def version_request(tmp_path: Path, text: str | None) -> list[str]:
    version_file = tmp_path / "version.txt"
    if text is not None:
        version_file.write_text(text)
    request = ReleaseRequest(
        tag="v0.1.0", dist=tmp_path / "dist", plugin_yaml=make_plugin(tmp_path), version_file=version_file
    )
    return check_release(request)


def test_version_file_equal_to_tag_is_accepted(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert version_request(tmp_path, "0.1.0\n") == []


def test_version_file_other_than_tag_fails(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert "version file" in version_request(tmp_path, "0.0.9\n")[0]


def test_absent_version_file_is_not_required(tmp_path: Path) -> None:
    make_dist(tmp_path, "0.1.0")
    assert version_request(tmp_path, None) == []


def test_release_please_rewrite_moves_plugin_version_line(tmp_path: Path) -> None:
    """The generic updater rewrites the semver on the annotated lines only (version and internal pins)."""
    repo_plugin = Path(__file__).resolve().parents[2] / "plugin" / "plugin.yaml"
    lines = repo_plugin.read_text(encoding="utf-8").splitlines()
    annotated = [line for line in lines if "x-release-please-version" in line]
    assert [a.split()[0] for a in annotated] == ["version:", "-", "-"]  # version + admin/client pins
    rewritten = [
        re.sub(r"\d+\.\d+\.\d+", "0.1.9", line) if "x-release-please-version" in line else line
        for line in lines
    ]
    (tmp_path / "plugin.yaml").write_text("\n".join(rewritten) + "\n")
    make_dist(tmp_path, "0.1.9")
    request = ReleaseRequest(tag="v0.1.9", dist=tmp_path / "dist", plugin_yaml=tmp_path / "plugin.yaml")
    assert check_release(request) == []
    assert [a for a, b in zip(lines, rewritten, strict=True) if a != b] == annotated


def test_plugin_yaml_extra_file_is_generic_only() -> None:
    """A plain string .yaml extra-file makes release-please re-dump the YAML and drop the annotations."""
    root = Path(__file__).resolve().parents[2]
    config = json.loads((root / "release-please-config.json").read_text(encoding="utf-8"))
    extras = config["packages"]["."]["extra-files"]
    assert {"type": "generic", "path": "plugin/plugin.yaml"} in extras
    assert all(isinstance(extra, dict) for extra in extras)

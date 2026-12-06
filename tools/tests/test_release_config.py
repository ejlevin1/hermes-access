"""release-config-check against tmp repo trees built from the real files."""

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest
from hac_tools.cli import app
from hac_tools.release_config import ReleaseConfigRequest, check_release_config
from hac_tools.release_versions import workspace_members
from typer.testing import CliRunner

REPO = Path(__file__).resolve().parents[2]
WORKFLOWS = ".github/workflows"
MEMBERS = (
    "packages/hermes-access-admin/pyproject.toml",
    "packages/hermes-access-cli/pyproject.toml",
    "packages/hermes-access-client/pyproject.toml",
    "plugin/pyproject.toml",
    "portal/backend/pyproject.toml",
)
FILES = (
    ".release-please-manifest.json",
    "release-please-config.json",
    "plugin/plugin.yaml",
    "pyproject.toml",
    "uv.lock",
    *MEMBERS,
    f"{WORKFLOWS}/ci.yml",
    f"{WORKFLOWS}/release.yml",
    f"{WORKFLOWS}/release-please.yml",
)
CONFIG = "release-please-config.json"
SETUP_UV = "astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A copy of the real wiring files."""
    for rel in FILES:
        dest = tmp_path / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / rel, dest)
    return tmp_path


def problems(root: Path) -> list[str]:
    return check_release_config(ReleaseConfigRequest(root=root))


def edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text()
    assert old in text, old
    path.write_text(text.replace(old, new, 1))


def manifest_version(root: Path) -> str:
    data = cast("dict[str, str]", json.loads((root / ".release-please-manifest.json").read_text()))
    return data["."]


def other_version(version: str) -> str:
    """A different X.Y.Z than `version` (patch bumped)."""
    major, minor, patch = (int(part) for part in version.split("."))
    return f"{major}.{minor}.{patch + 1}"


def edit_json(root: Path, rel: str, change: Callable[[dict[str, object]], None]) -> None:
    path = root / rel
    data = cast("dict[str, object]", json.loads(path.read_text()))
    change(data)
    path.write_text(json.dumps(data))


def extra_files(root: Path) -> list[dict[str, str]]:
    config = cast("dict[str, dict[str, dict[str, object]]]", json.loads((root / CONFIG).read_text()))
    return cast("list[dict[str, str]]", config["packages"]["."]["extra-files"])


def drop_extra_file(root: Path, entry: dict[str, str]) -> None:
    def drop(data: dict[str, object]) -> None:
        extras = cast("dict[str, dict[str, list[object]]]", data["packages"])["."]["extra-files"]
        assert entry in extras, entry
        extras.remove(entry)

    edit_json(root, CONFIG, drop)


def test_real_repo_files_pass() -> None:
    assert problems(REPO) == []


def test_copy_passes(tree: Path) -> None:
    assert problems(tree) == []


def test_manifest_plugin_version_drift(tree: Path) -> None:
    current = manifest_version(tree)
    other = other_version(current)
    edit(tree, ".release-please-manifest.json", current, other)
    assert any(f"version {current} != manifest version {other}" in p for p in problems(tree))


def test_admin_range_excludes_version(tree: Path) -> None:
    current = manifest_version(tree)
    major = int(current.split(".")[0])
    text = (tree / "plugin/plugin.yaml").read_text()
    line = next(ln for ln in text.splitlines() if '"hermes-access-admin==' in ln)
    (tree / "plugin/plugin.yaml").write_text(
        text.replace(line, f'  - "hermes-access-admin>={major + 1}.0.0" # x-release-please-version', 1)
    )
    assert any(f"is not an exact =={current} pin" in p for p in problems(tree))


def test_version_annotation_missing(tree: Path) -> None:
    edit(tree, "plugin/plugin.yaml", " # x-release-please-version", "")
    assert any("version line lacks # x-release-please-version" in p for p in problems(tree))


def test_second_package_in_config(tree: Path) -> None:
    def add(data: dict[str, object]) -> None:
        cast("dict[str, object]", data["packages"])["packages/x"] = {}

    edit_json(tree, "release-please-config.json", add)
    assert any("packages must be exactly" in p for p in problems(tree))


def test_component_in_tag(tree: Path) -> None:
    edit(
        tree,
        "release-please-config.json",
        '"include-component-in-tag": false',
        '"include-component-in-tag": true',
    )
    assert any("include-component-in-tag must be false" in p for p in problems(tree))


def test_plugin_extra_file_missing(tree: Path) -> None:
    drop_extra_file(tree, {"type": "generic", "path": "plugin/plugin.yaml"})
    assert any("extra-files lacks {type: generic, path: plugin/plugin.yaml}" in p for p in problems(tree))


def test_missing_dispatch(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release-please.yml", "gh workflow run release.yml", "echo release.yml")
    assert any("does not run `gh workflow run release.yml`" in p for p in problems(tree))


def test_missing_actions_write(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release-please.yml", "      actions: write", "      contents: read")
    assert any("actions: write" in p for p in problems(tree))


def test_publish_job_wrong_environment(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "environment: pypi-admin", "environment: pypi")
    assert any("publish-admin environment is pypi, want pypi-admin" in p for p in problems(tree))


def test_publish_job_missing_environment(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "    environment: pypi-cli\n", "")
    assert any("publish-cli environment is None" in p for p in problems(tree))


def test_publish_job_extra_permission(tree: Path) -> None:
    path = tree / WORKFLOWS / "release.yml"
    head, marker, tail = path.read_text().partition("  publish-cli:")
    path.write_text(
        head
        + marker
        + tail.replace("      id-token: write", "      id-token: write\n      contents: write", 1)
    )
    assert any("publish-cli permissions must be exactly id-token: write" in p for p in problems(tree))


def test_publish_image_job_is_present_and_exact() -> None:
    text = (REPO / WORKFLOWS / "release.yml").read_text()
    job = text.partition("  publish-image:")[2]
    assert "runs-on: ubuntu-24.04-arm" in job
    assert "ghcr.io/ejlevin1/hermes-access-portal:" in job
    assert "platforms: linux/arm64" in job
    assert "persist-credentials: false" in job


def test_publish_image_missing(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "  publish-image:", "  publish-other:")
    assert any("missing job publish-image" in p for p in problems(tree))


def test_publish_image_extra_permission(tree: Path) -> None:
    edit(
        tree,
        f"{WORKFLOWS}/release.yml",
        "      packages: write\n",
        "      packages: write\n      id-token: write\n",
    )
    assert any(
        "publish-image permissions must be exactly contents: read + packages: write" in p
        for p in problems(tree)
    )


def test_publish_image_missing_permission(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "      packages: write\n", "")
    assert any("publish-image permissions must be exactly" in p for p in problems(tree))


def test_publish_image_wrong_image_name(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release.yml", "ghcr.io/ejlevin1/hermes-access-portal:", "ghcr.io/someone/else:")
    assert any(
        "publish-image must push tags under ghcr.io/ejlevin1/hermes-access-portal:" in p
        for p in problems(tree)
    )


def test_packages_write_only_on_publish_image(tree: Path) -> None:
    edit(
        tree,
        f"{WORKFLOWS}/release.yml",
        "    environment: pypi-cli\n    permissions:\n      id-token: write",
        "    environment: pypi-cli\n    permissions:\n      id-token: write\n      packages: write",
    )
    found = problems(tree)
    assert any("publish-cli must not have `packages: write`" in p for p in found)
    assert any("publish-cli permissions must be exactly id-token: write" in p for p in found)


def test_packages_write_in_another_workflow(tree: Path) -> None:
    edit(
        tree,
        f"{WORKFLOWS}/release-please.yml",
        "      actions: write",
        "      actions: write\n      packages: write",
    )
    assert any("release-please.yml: publish must not have `packages: write`" in p for p in problems(tree))


def test_unpinned_uses(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/ci.yml", SETUP_UV, "astral-sh/setup-uv@v10")
    assert any("astral-sh/setup-uv@v10` is not pinned" in p for p in problems(tree))


def test_release_yml_renamed(tree: Path) -> None:
    (tree / WORKFLOWS / "release.yml").rename(tree / WORKFLOWS / "publish.yml")
    assert any("release.yml: missing" in p for p in problems(tree))


def test_malformed_files_give_one_line(tree: Path) -> None:
    config = tree / "release-please-config.json"
    config.write_text("{nope")
    assert problems(tree) == ["release-config: release-please-config.json: not valid JSON"]
    config.unlink()
    assert problems(tree) == ["release-config: release-please-config.json: cannot read the file"]


def test_malformed_workflow_yaml(tree: Path) -> None:
    (tree / WORKFLOWS / "ci.yml").write_text("a: [unclosed")
    assert problems(tree) == [f"release-config: {WORKFLOWS}/ci.yml: not valid YAML"]


def test_cli_ok_and_failure(tree: Path) -> None:
    runner = CliRunner()
    ok = runner.invoke(app, ["release-config-check", "--root", str(tree)])
    assert ok.exit_code == 0
    assert "release-config-check: ok" in ok.output
    current = manifest_version(tree)
    edit(tree, ".release-please-manifest.json", current, other_version(current))
    assert runner.invoke(app, ["release-config-check", "--root", str(tree)]).exit_code == 1


def test_include_v_in_tag_false(tree: Path) -> None:
    edit(tree, "release-please-config.json", '"include-v-in-tag": true', '"include-v-in-tag": false')
    assert any("include-v-in-tag must be true" in p for p in problems(tree))


def test_publish_not_conditioned_on_release_created(tree: Path) -> None:
    edit(tree, f"{WORKFLOWS}/release-please.yml", "release_created == 'true'", "always()")
    assert any("not conditioned on release_created" in p for p in problems(tree))


def test_manifest_version_shape(tree: Path) -> None:
    edit(tree, ".release-please-manifest.json", manifest_version(tree), "1.2")
    assert any("X.Y.Z" in p for p in problems(tree))


def test_duplicate_admin_requirement(tree: Path) -> None:
    text = (tree / "plugin/plugin.yaml").read_text()
    line = next(ln for ln in text.splitlines() if '"hermes-access-admin==' in ln)
    (tree / "plugin/plugin.yaml").write_text(text.replace(line, f"{line}\n{line}", 1))
    assert any("expected exactly one" in p for p in problems(tree))


# Lockstep: every package ships at the manifest version and pins its siblings exactly (the v0.1.3 gateway
# outage: a loose `hermes-access-admin>=0.1.0,<0.2.0` / unpinned client let a stale lock keep client 0.1.1).


def member_version_line(root: Path, rel: str) -> str:
    return next(ln for ln in (root / rel).read_text().splitlines() if ln.lstrip().startswith("version ="))


@pytest.mark.parametrize("rel", MEMBERS)
def test_member_version_drift(tree: Path, rel: str) -> None:
    current = manifest_version(tree)
    line = member_version_line(tree, rel)
    edit(tree, rel, line, line.replace(current, other_version(current)))
    assert (
        f"release-config: {rel}: version {other_version(current)} != manifest version {current}"
        in problems(tree)
    )


@pytest.mark.parametrize("rel", MEMBERS)
def test_member_dynamic_version_fails(tree: Path, rel: str) -> None:
    edit(tree, rel, member_version_line(tree, rel), 'dynamic = ["version"]')
    assert any(f"{rel}: version must be static" in p for p in problems(tree))


@pytest.mark.parametrize("rel", MEMBERS)
def test_member_version_annotation_missing(tree: Path, rel: str) -> None:
    line = member_version_line(tree, rel)
    edit(tree, rel, line, line.replace(" # x-release-please-version", ""))
    assert f"release-config: {rel}: the version line lacks # x-release-please-version" in problems(tree)


INTERNAL_PINS = (
    ("packages/hermes-access-admin/pyproject.toml", "hermes-access-client"),
    ("packages/hermes-access-cli/pyproject.toml", "hermes-access-admin"),
    ("packages/hermes-access-cli/pyproject.toml", "hermes-access-client"),
    ("plugin/pyproject.toml", "hermes-access-admin"),
    ("plugin/pyproject.toml", "hermes-access-client"),
    ("plugin/plugin.yaml", "hermes-access-admin"),
    ("plugin/plugin.yaml", "hermes-access-client"),
    ("portal/backend/pyproject.toml", "hermes-access-client"),
)


@pytest.mark.parametrize(("rel", "dep"), INTERNAL_PINS)
@pytest.mark.parametrize("spec", ["", ">=0.1.0,<0.2.0", ">={v}", "~={v}"])
def test_internal_pin_not_exact(tree: Path, rel: str, dep: str, spec: str) -> None:
    current = manifest_version(tree)
    loose = spec.format(v=current)
    edit(tree, rel, f'"{dep}=={current}"', f'"{dep}{loose}"')
    assert f"release-config: {rel}: '{dep}{loose}' is not an exact =={current} pin" in problems(tree)


@pytest.mark.parametrize(("rel", "dep"), INTERNAL_PINS)
def test_internal_pin_other_version(tree: Path, rel: str, dep: str) -> None:
    current = manifest_version(tree)
    edit(tree, rel, f'"{dep}=={current}"', f'"{dep}=={other_version(current)}"')
    assert any(
        f"'{dep}=={other_version(current)}' is not an exact =={current} pin" in p for p in problems(tree)
    )


@pytest.mark.parametrize(("rel", "dep"), INTERNAL_PINS)
def test_internal_pin_annotation_missing(tree: Path, rel: str, dep: str) -> None:
    current = manifest_version(tree)
    text = (tree / rel).read_text()
    line = next(ln for ln in text.splitlines() if f'"{dep}=={current}"' in ln)
    edit(tree, rel, line, line.replace(" # x-release-please-version", ""))
    assert f"release-config: {rel}: the '{dep}=={current}' line lacks # x-release-please-version" in problems(
        tree
    )


@pytest.mark.parametrize("rel", MEMBERS)
def test_member_pyproject_not_an_extra_file(tree: Path, rel: str) -> None:
    drop_extra_file(tree, {"type": "generic", "path": rel})
    assert f"release-config: {CONFIG}: extra-files lacks {{type: generic, path: {rel}}}" in problems(tree)


@pytest.mark.parametrize("rel", MEMBERS)
def test_member_pyproject_extra_file_must_be_generic(tree: Path, rel: str) -> None:
    """A plain .toml extra-file gets release-please's toml updater, which ignores the pin annotations."""

    def plain(data: dict[str, object]) -> None:
        extras = cast("dict[str, dict[str, list[object]]]", data["packages"])["."]["extra-files"]
        extras[extras.index({"type": "generic", "path": rel})] = rel

    edit_json(tree, CONFIG, plain)
    found = problems(tree)
    assert f"release-config: {CONFIG}: extra-files lacks {{type: generic, path: {rel}}}" in found
    assert f"release-config: {CONFIG}: unexpected extra-files entry {rel}" in found


PACKAGES = (
    "hermes-access-admin",
    "hermes-access-cli",
    "hermes-access-client",
    "hermes-access-plugin",
    "hermes-access-portal",
)
PLEASE = f"{WORKFLOWS}/release-please.yml"


@pytest.mark.parametrize("name", PACKAGES)
def test_uv_lock_extra_file_rejected(tree: Path, name: str) -> None:
    """The v0.1.4 release PR: release-please did not apply these, so the lock stayed at the old version."""
    entry = {"type": "toml", "path": "uv.lock", "jsonpath": f"$.package[?(@.name=='{name}')].version"}

    def add(data: dict[str, object]) -> None:
        cast("dict[str, dict[str, list[object]]]", data["packages"])["."]["extra-files"].append(entry)

    edit_json(tree, CONFIG, add)
    assert problems(tree) == [
        f"release-config: {CONFIG}: uv.lock must not be an extra-file (release-please does not apply it;"
        " the release-pr-lock job re-locks the release PR)"
    ]


def edit_lock_job(root: Path, old: str, new: str) -> None:
    path = root / PLEASE
    head, marker, tail = path.read_text().partition("  release-pr-lock:")
    assert marker, "release-pr-lock job"
    assert old in tail, old
    path.write_text(head + marker + tail.replace(old, new, 1))


def test_lock_job_missing(tree: Path) -> None:
    edit(tree, PLEASE, "  release-pr-lock:", "  something-else:")
    assert f"release-config: {PLEASE}: no `release-pr-lock` job re-locking uv.lock on the release PR" in (
        problems(tree)
    )


def test_lock_job_not_conditioned_on_prs_created(tree: Path) -> None:
    edit_lock_job(tree, "needs.release-please.outputs.prs_created == 'true'", "always()")
    assert f"release-config: {PLEASE}: release-pr-lock job is not conditioned on prs_created" in problems(
        tree
    )


def test_lock_job_must_need_release_please(tree: Path) -> None:
    edit_lock_job(tree, "    needs: release-please\n", "")
    assert f"release-config: {PLEASE}: release-pr-lock job must need the release-please job" in problems(tree)


def test_lock_job_needs_as_list(tree: Path) -> None:
    edit_lock_job(tree, "    needs: release-please\n", "    needs: [release-please]\n")
    assert problems(tree) == []


def test_lock_job_does_not_run_the_command(tree: Path) -> None:
    edit_lock_job(tree, "./hacdev release-pr-lock", "uv lock && echo")
    assert (
        f"release-config: {PLEASE}: release-pr-lock job does not run `./hacdev release-pr-lock`"
        in problems(tree)
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("      contents: write\n", "      contents: write\n      pull-requests: write\n"),
        ("      contents: write\n", "      contents: read\n"),
    ],
)
def test_lock_job_permissions_exact(tree: Path, old: str, new: str) -> None:
    edit_lock_job(tree, old, new)
    assert any(
        p.startswith(f"release-config: {PLEASE}: release-pr-lock permissions must be exactly contents: write")
        for p in problems(tree)
    )


def test_uv_lock_version_drift(tree: Path) -> None:
    current = manifest_version(tree)
    edit(
        tree,
        "uv.lock",
        f'name = "hermes-access-client"\nversion = "{current}"',
        'name = "hermes-access-client"\nversion = "0.1.1"',
    )
    assert (
        f"release-config: uv.lock: hermes-access-client is locked at 0.1.1 != manifest version {current}"
        in problems(tree)
    )


def test_every_workspace_member_is_checked(tree: Path) -> None:
    found = {m.rel for m in workspace_members(tree)}
    assert found == set(MEMBERS)


def simulate_release_please_bump(root: Path, new: str) -> None:
    """What release-please writes on the release PR: generic extra-files rewrite annotated lines."""
    for entry in extra_files(root):
        assert entry["type"] == "generic", entry
        path = root / entry["path"]
        path.write_text(
            "\n".join(
                re.sub(r"\d+\.\d+\.\d+", new, ln) if "x-release-please-version" in ln else ln
                for ln in path.read_text().split("\n")
            )
        )
    edit(root, ".release-please-manifest.json", manifest_version(root), new)


def simulate_release_pr_lock(root: Path, new: str) -> None:
    """What `uv lock` in the release-pr-lock job does to the workspace members' locked versions."""
    text = (root / "uv.lock").read_text()
    for name in PACKAGES:
        text = re.sub(rf'(name = "{name}"\nversion = )"[^"]+"', rf'\g<1>"{new}"', text)
    (root / "uv.lock").write_text(text)


def test_one_release_bumps_every_version_and_pin_together(tree: Path) -> None:
    old = manifest_version(tree)
    new = other_version(old)
    simulate_release_please_bump(tree, new)
    assert problems(tree) == [
        f"release-config: uv.lock: {name} is locked at {old} != manifest version {new}" for name in PACKAGES
    ]
    simulate_release_pr_lock(tree, new)
    assert problems(tree) == []
    for rel in MEMBERS:
        assert member_version_line(tree, rel).split('"')[1] == new
    for rel, dep in INTERNAL_PINS:
        assert f'"{dep}=={new}"' in (tree / rel).read_text()

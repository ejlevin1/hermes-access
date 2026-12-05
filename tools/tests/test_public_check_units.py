"""Unit tests with a fake runner: argv shapes, gitleaks wrapper, diff parsing, installer."""

import hashlib
import io
import tarfile
from collections.abc import Sequence
from pathlib import Path

import pytest
from hac_tools.public_check.check import expand_pre_push, run_public_check
from hac_tools.public_check.git import parse_added_lines
from hac_tools.public_check.gitleaks import MISSING_MESSAGE, gitleaks_argv, scan_secrets
from hac_tools.public_check.install_gitleaks import (
    InstallError,
    Target,
    append_github_path,
    detect_target,
    expected_sha256,
    install_gitleaks,
    verify_sha256,
)
from hac_tools.public_check.model import CommandNotFoundError, CommandResult, Mode, Request
from hac_tools.public_check.patterns import EMAIL_OK

Z = "0" * 40
A = "a" * 40
B = "b" * 40


class FakeRunner:
    def __init__(self, *, missing: str | None = None, rc: int = 0) -> None:
        self.calls: list[list[str]] = []
        self.missing = missing
        self.rc = rc

    def run(self, argv: Sequence[str], *, cwd: Path, stdin: str | None = None) -> CommandResult:  # noqa: ARG002
        self.calls.append(list(argv))
        if argv[0] == self.missing:
            raise CommandNotFoundError(argv[0])
        if argv[:2] == ["git", "rev-parse"]:
            return CommandResult(rc=0, stdout=f"{cwd}\n", stderr="")
        return CommandResult(rc=self.rc if argv[0] == "gitleaks" else 0, stdout="", stderr="")


@pytest.mark.parametrize(
    ("mode", "revs", "expected"),
    [
        (
            Mode.STAGED,
            "",
            ["gitleaks", "git", "--pre-commit", "--staged", "--no-banner", "--redact", "-l", "warn", "."],
        ),
        (
            Mode.RANGE,
            "x --not --remotes",
            ["gitleaks", "git", "--log-opts=x --not --remotes", "--no-banner", "--redact", "-l", "warn", "."],
        ),
        (Mode.ALL, "", ["gitleaks", "dir", "--no-banner", "--redact", "-l", "warn", "."]),
        (
            Mode.HISTORY,
            "",
            ["gitleaks", "git", "--log-opts=--all", "--no-banner", "--redact", "-l", "warn", "."],
        ),
    ],
)
def test_gitleaks_argv_per_mode(mode: Mode, revs: str, expected: list[str]) -> None:
    assert gitleaks_argv(Request(mode=mode, revs=revs)) == expected


def test_gitleaks_missing_is_exit_one_with_message(tmp_path: Path) -> None:
    assert scan_secrets(FakeRunner(missing="gitleaks"), tmp_path, Request(mode=Mode.ALL)) == (
        1,
        [MISSING_MESSAGE],
    )


def test_gitleaks_failure_message(tmp_path: Path) -> None:
    rc, lines = scan_secrets(FakeRunner(rc=1), tmp_path, Request(mode=Mode.ALL))
    assert rc == 1
    assert lines[-1].startswith("public-check: gitleaks found a secret.")


def test_pre_push_expansion() -> None:
    stdin = f"r {A} r {Z}\nr {A} r {B}\n(delete) {Z} r {B}\n"
    got = [r.revs for r in expand_pre_push(stdin)]
    assert got == [f"{A} --not --remotes", f"{B}..{A}"]


def test_pre_push_new_branch_argv_is_three_items(tmp_path: Path) -> None:
    runner = FakeRunner()
    request = Request(mode=Mode.PRE_PUSH, stdin=f"r {A} r {Z}\n")
    result = run_public_check(request, runner=runner, env={"CI": "1"}, account_home=tmp_path, cwd=tmp_path)
    log = next(c for c in runner.calls if "log" in c[:8])
    assert log[log.index(A) : log.index(A) + 3] == [A, "--not", "--remotes"]
    assert result.rc == 0


def test_parse_added_lines_tracks_numbers_and_skips_deletions() -> None:
    diff = (
        "diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -1,2 +5,2 @@\n-old\n+new one\n+++ tricky\n"
        "diff --git a/g b/g\n--- a/g\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n"
    )
    lines = parse_added_lines(diff)
    assert [(x.file, x.line, x.text) for x in lines] == [("f", 5, "new one"), ("f", 6, "++ tricky")]


def make_tarball(payload: bytes) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        info = tarfile.TarInfo("gitleaks")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


class FakeFetcher:
    def __init__(self, files: dict[str, bytes]) -> None:
        self.files = files

    def get(self, url: str) -> bytes:
        return self.files[url.rsplit("/", 1)[1]]


def test_install_verifies_and_extracts(tmp_path: Path) -> None:
    target = Target(version="9.9.9", os_name="linux", arch="x64")
    tarball = make_tarball(b"binary")
    sums = f"{hashlib.sha256(tarball).hexdigest()}  {target.tarball}\n{'0' * 64}  other.tar.gz\n"
    fetcher = FakeFetcher({target.tarball: tarball, target.checksums: sums.encode()})
    binary = install_gitleaks(fetcher, target, tmp_path / "bin")
    assert binary.read_bytes() == b"binary"
    assert binary.stat().st_mode & 0o111


def test_install_rejects_bad_checksum(tmp_path: Path) -> None:
    target = Target(version="9.9.9", os_name="darwin", arch="arm64")
    sums = f"{'0' * 64}  {target.tarball}\n"
    fetcher = FakeFetcher({target.tarball: make_tarball(b"x"), target.checksums: sums.encode()})
    with pytest.raises(InstallError, match="mismatch"):
        install_gitleaks(fetcher, target, tmp_path / "bin")
    assert not (tmp_path / "bin").exists()


def test_checksum_helpers_and_platform() -> None:
    with pytest.raises(InstallError):
        expected_sha256("abc  other\n", "wanted")
    with pytest.raises(InstallError):
        verify_sha256(b"data", "0" * 64)
    assert detect_target("1.0.0", "Darwin", "arm64").tarball == "gitleaks_1.0.0_darwin_arm64.tar.gz"
    with pytest.raises(InstallError):
        detect_target("1.0.0", "Windows", "AMD64")


def test_append_github_path(tmp_path: Path) -> None:
    gh = tmp_path / "gh"
    append_github_path(gh, tmp_path / "bin")
    assert gh.read_text() == f"{tmp_path / 'bin'}\n"


def test_parse_added_lines_never_drops_unplaceable_file() -> None:
    diff = "diff --git x y\n+++ weird-header\n@@ -0,0 +1,2 @@\n+a\n+b\n"
    found = parse_added_lines(diff)
    assert [(f.file, f.line, f.text) for f in found] == [
        ("<unparsed-file>", 1, "a"),
        ("<unparsed-file>", 2, "b"),
    ]


def test_example_domains_are_exempt_in_any_case() -> None:
    for addr in ("bob@example.com", "Bob@Example.com", "alice@EXAMPLE.ORG"):
        assert EMAIL_OK.search(addr), addr
    assert not EMAIL_OK.search("bob@" + "examples" + ".com")

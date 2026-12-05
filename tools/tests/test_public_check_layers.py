"""Layer 2 (system info) and layer 1 (gitleaks) against real temp git repos."""

import shutil
from pathlib import Path

import pytest
from gitrepo import Repo, join
from hac_tools.public_check.check import run_public_check
from hac_tools.public_check.model import Mode, Request
from hac_tools.public_check.runner import SubprocessRunner

BAD = {
    "home path": join("see /Us", "ers/someone/project here"),
    "linux home": join("see /ho", "me/someone/project here"),
    "private ip": join("host 1", "0.1.2.3 up"),
    "lan ip": join("host 192.", "168.1.20 up"),
    "real email": join("mail someone", "@corp", "mail.io now"),
    "personal word": "my zebrafoo thing",
    "cf access": join("https://team.cloudflare", "access.com/x"),
}
GOOD = {
    "example": "mail alice@example.com or https://example.com",
    "noreply": join("no", "reply@corp", "mail.io"),
    "github noreply": join("1+x", "@users.nor", "eply.github.com"),
    "tilde": "see ~/project/file and <home>/x",
    "public ip": "dns 8.8.8.8",
}


def stage(repo: Repo, text: str) -> None:
    repo.write("f.txt", text)
    repo.git("add", "f.txt")


@pytest.mark.adapter
@pytest.mark.parametrize("text", BAD.values(), ids=BAD.keys())
def test_staged_blocks_system_info(repo: Repo, text: str) -> None:
    stage(repo, text)
    result = repo.check(Mode.STAGED)
    assert result.rc == 1
    assert any(line.startswith("system info: f.txt:1: matched /") for line in result.err)
    assert "1 line(s) carry machine/system details" in result.err[-1]


@pytest.mark.adapter
@pytest.mark.parametrize("text", GOOD.values(), ids=GOOD.keys())
def test_staged_passes_clean_text(repo: Repo, text: str) -> None:
    stage(repo, text)
    result = repo.check(Mode.STAGED)
    assert (result.rc, result.out) == (0, ("public-check: ok (--staged)",))


@pytest.mark.adapter
def test_output_never_echoes_matched_text(repo: Repo) -> None:
    secretish = join("someone", "@corp", "mail.io")
    stage(repo, f"a {secretish} b {BAD['private ip']}")
    result = repo.check(Mode.STAGED)
    assert result.rc == 1
    assert secretish not in "\n".join(result.err)
    assert join("1", "0.1.2.3") not in "\n".join(result.err)


@pytest.mark.adapter
def test_mixed_ok_and_real_email_still_blocks(repo: Repo) -> None:
    stage(repo, join("alice@example.com and bob", "@corp", "mail.io"))
    assert repo.check(Mode.STAGED).rc == 1


@pytest.mark.adapter
def test_all_mode_one_pass_finds_tracked_hits(repo: Repo) -> None:
    repo.commit("a.txt", BAD["home path"])
    result = repo.check(Mode.ALL)
    assert result.rc == 1
    assert "system info: a.txt:1: matched /" in result.err[0]


@pytest.mark.adapter
def test_all_mode_ok_on_clean_repo(repo: Repo) -> None:
    assert repo.check(Mode.ALL).out == ("public-check: ok (--all)",)


@pytest.mark.adapter
def test_allow_file_exempts_line(repo: Repo) -> None:
    repo.commit(".public-check-allow", "# allowed\nzebrafoo")
    stage(repo, BAD["personal word"])
    assert repo.check(Mode.STAGED).rc == 0
    repo.commit("g.txt", BAD["personal word"])
    assert repo.check(Mode.ALL).rc == 0


@pytest.mark.adapter
def test_history_finds_removed_hit_and_baseline_skips_it(repo: Repo) -> None:
    bad_sha = repo.commit("old.txt", BAD["private ip"])
    repo.commit("old.txt", "clean now")
    assert repo.check(Mode.HISTORY).rc == 1
    repo.write(".public-check-baseline", f"# accepted\n{bad_sha} legacy\n")
    repo.git("add", ".public-check-baseline")
    repo.git("commit", "-q", "-m", "baseline")
    assert repo.check(Mode.HISTORY).rc == 0


@pytest.mark.adapter
def test_range_word_split_scans_new_commits(repo: Repo) -> None:
    repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    sha = repo.commit("n.txt", BAD["lan ip"])
    result = repo.check(Mode.RANGE, revs=f"{sha} --not --remotes")
    assert result.rc == 1
    assert "n.txt:1" in result.err[0]


@pytest.mark.adapter
def test_pre_push_new_branch_and_update_ranges(repo: Repo) -> None:
    zeros = "0" * 40
    repo.git("update-ref", "refs/remotes/origin/main", "HEAD")
    base = repo.git("rev-parse", "HEAD")
    repo.git("checkout", "-q", "-b", "feature")
    bad = repo.commit("n.txt", BAD["real email"])
    new_branch = f"refs/heads/feature {bad} refs/heads/feature {zeros}\n"
    assert repo.check(Mode.PRE_PUSH, stdin=new_branch).rc == 1
    update = f"refs/heads/feature {bad} refs/heads/feature {base}\n"
    assert repo.check(Mode.PRE_PUSH, stdin=update).rc == 1
    clean_update = f"refs/heads/feature {base} refs/heads/feature {base}\n"
    assert repo.check(Mode.PRE_PUSH, stdin=clean_update).out == ("public-check: ok (--pre-push)",)


@pytest.mark.adapter
def test_pre_push_delete_is_skipped(repo: Repo) -> None:
    line = f"(delete) {'0' * 40} refs/heads/gone {repo.git('rev-parse', 'HEAD')}\n"
    assert repo.check(Mode.PRE_PUSH, stdin=line).rc == 0


@pytest.mark.adapter
def test_missing_personal_file_notes_unless_ci(repo: Repo) -> None:
    repo.patterns.unlink()
    assert repo.check(Mode.ALL, ci=True).err == ()
    assert "no personal patterns file" in repo.check(Mode.ALL, ci=False).err[0]


needs_gitleaks = pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks not installed")


@needs_gitleaks
@pytest.mark.adapter
@pytest.mark.parametrize(
    "secret",
    [join("ghp_", "1A2b3C4d5E6f7G8h9I0j", "KlMnOpQrStUvWxYz12"), join("AKIA", "QYLPMN5HHHFPZAM2")],
    ids=["github-pat", "aws-key"],
)
def test_gitleaks_blocks_synthetic_secret(repo: Repo, secret: str) -> None:
    stage(repo, f'token = "{secret}"')
    result = repo.check(Mode.STAGED)
    assert result.rc == 1
    assert any("gitleaks found a secret" in line for line in result.err)
    assert secret not in "\n".join(result.err)


@needs_gitleaks
@pytest.mark.adapter
def test_gitleaks_clean_staged_ok(repo: Repo) -> None:
    stage(repo, "nothing here")
    assert repo.check(Mode.STAGED).rc == 0


@pytest.mark.adapter
def test_git_failure_is_reported(tmp_path: Path) -> None:
    outside = tmp_path / "nogit"
    outside.mkdir()
    env = {"GIT_CEILING_DIRECTORIES": str(tmp_path)}
    request = Request(mode=Mode.ALL)
    result = run_public_check(request, runner=SubprocessRunner(), env=env, account_home=tmp_path, cwd=outside)
    assert result.rc == 1


@pytest.mark.adapter
@pytest.mark.parametrize(
    ("config", "name"),
    [
        (("diff.noprefix", "true"), "f.txt"),
        (("diff.mnemonicPrefix", "true"), "f.txt"),
        (("core.quotePath", "true"), "café.txt"),
        (("core.quotePath", "false"), "café.txt"),
        (("core.quotePath", "true"), 'we"ird.txt'),
    ],
    ids=["noprefix", "mnemonic", "quoted-nonascii", "unquoted-nonascii", "quote-char"],
)
def test_staged_blocks_under_user_diff_config(repo: Repo, config: tuple[str, str], name: str) -> None:
    repo.git("config", *config)
    repo.write(name, BAD["private ip"])
    repo.git("add", name)
    result = repo.check(Mode.STAGED)
    assert result.rc == 1
    assert any(line.startswith("system info: ") for line in result.err)

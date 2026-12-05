"""Layer 1: secrets, via the gitleaks binary."""

from pathlib import Path

from hac_tools.public_check.model import CommandNotFoundError, Mode, Request
from hac_tools.public_check.ports import CommandRunner

FAIL_MESSAGE = "public-check: gitleaks found a secret. Remove it; rotate it if it was ever pushed."
MISSING_MESSAGE = "public-check: gitleaks is not installed (try `./hacdev install-gitleaks --help`)."
_COMMON = ["--no-banner", "--redact", "-l", "warn"]
_LOCATION_KEYS = ("File:", "Line:", "RuleID:", "Commit:")


def gitleaks_argv(request: Request) -> list[str]:
    """The gitleaks command line for one (non pre-push) request."""
    match request.mode:
        case Mode.STAGED:
            return ["gitleaks", "git", "--pre-commit", "--staged", *_COMMON, "."]
        case Mode.RANGE:
            return ["gitleaks", "git", f"--log-opts={request.revs}", *_COMMON, "."]
        case Mode.ALL:
            return ["gitleaks", "dir", *_COMMON, "."]
        case _:
            return ["gitleaks", "git", "--log-opts=--all", *_COMMON, "."]


def scan_secrets(runner: CommandRunner, root: Path, request: Request) -> tuple[int, list[str]]:
    """Return (rc, message lines); rc 0 = clean. Echoes only gitleaks' redacted locations."""
    try:
        done = runner.run(gitleaks_argv(request), cwd=root)
    except CommandNotFoundError:
        return 1, [MISSING_MESSAGE]
    if done.rc == 0:
        return 0, []
    seen = [
        ln.strip() for ln in (done.stdout + done.stderr).splitlines() if ln.strip().startswith(_LOCATION_KEYS)
    ]
    return 1, [*seen, FAIL_MESSAGE]

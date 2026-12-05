"""Pattern sources: generic regexes, the email exemption, personal patterns, allow and baseline files."""

import re
from collections.abc import Mapping
from pathlib import Path

from hac_tools.public_check.model import PatternError

GUARD_PATTERN_FILE = "tools/src/hac_tools/public_check/patterns.py"
ALLOW_FILE = ".public-check-allow"
BASELINE_FILE = ".public-check-baseline"
EXCLUDED = (GUARD_PATTERN_FILE, ALLOW_FILE, BASELINE_FILE)

GENERIC = (
    r"/Users/[A-Za-z0-9._-]+/",
    r"/home/[a-z_][a-z0-9_-]*/",
    r"[A-Za-z]:\\\\Users\\\\",
    r"(^|[^0-9.])10\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)",
    r"(^|[^0-9.])192\.168\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)",
    r"(^|[^0-9.])172\.(1[6-9]|2[0-9]|3[01])\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)",
    r"(^|[^0-9.])100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}([^0-9]|$)",
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}",
    r"/\.hermes/installs/[0-9a-f]{8,}",
    r"\.cloudflareaccess\.com",
)
# Domains are case-insensitive, so "Bob@Example.com" is a documentation address too.
EMAIL_OK = re.compile(
    r"@(example\.(com|org|net)|users\.noreply\.github\.com|localhost)\b|noreply@", re.IGNORECASE
)


def personal_patterns_path(env: Mapping[str, str], account_home: Path) -> Path:
    """`$PUBLIC_CHECK_PATTERNS` or `<account home>/.config/public-check/patterns`."""
    override = env.get("PUBLIC_CHECK_PATTERNS")
    return Path(override) if override else account_home / ".config" / "public-check" / "patterns"


def read_regex_lines(path: Path) -> list[str]:
    """Non-blank, non-`#` lines of a pattern file ([] when it is missing)."""
    if not path.is_file():
        return []
    lines = (raw.strip() for raw in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def compile_all(patterns: list[str]) -> list[tuple[str, re.Pattern[str]]]:
    """Compile each pattern, keeping its source for reports."""
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for pattern in patterns:
        try:
            compiled.append((pattern, re.compile(pattern)))
        except re.error as exc:
            msg = f"public-check: invalid regex /{pattern}/: {exc}"
            raise PatternError(msg) from exc
    return compiled


def read_baseline(root: Path) -> list[str]:
    """Commit shas (first token of each line) listed in `.public-check-baseline`."""
    return [line.split()[0] for line in read_regex_lines(root / BASELINE_FILE)]

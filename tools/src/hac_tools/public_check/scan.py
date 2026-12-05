"""Layer 2: match lines against the system-info patterns (never keeps the matched text)."""

import re

from hac_tools.public_check.model import Hit, SourceLine
from hac_tools.public_check.patterns import EMAIL_OK


def first_hit_pattern(
    text: str, patterns: list[tuple[str, re.Pattern[str]]], allow: list[tuple[str, re.Pattern[str]]]
) -> str | None:
    """Source of the first pattern with a non-exempt match in `text`, else None."""
    if any(rx.search(text) for _, rx in allow):
        return None
    for source, rx in patterns:
        for match in rx.finditer(text):
            found = match.group(0)
            if "@" in found and EMAIL_OK.search(found):
                continue
            return source
    return None


def find_hits(
    lines: list[SourceLine],
    patterns: list[tuple[str, re.Pattern[str]]],
    allow: list[tuple[str, re.Pattern[str]]],
) -> list[Hit]:
    """Hits among `lines` (candidate lines from git grep or the added lines of a diff)."""
    hits: list[Hit] = []
    for item in lines:
        source = first_hit_pattern(item.text, patterns, allow)
        if source is not None:
            hits.append(Hit(file=item.file, line=item.line, pattern=source))
    return hits

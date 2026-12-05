"""Format the outcome."""

from hac_tools.public_check.model import Hit, Mode, Result


def format_hit(hit: Hit) -> str:
    """One report line; names the pattern, never the matched text."""
    return f"system info: {hit.file}:{hit.line}: matched /{hit.pattern}/"


def build_result(mode: Mode, hits: list[Hit], secret_lines: list[str], notes: list[str]) -> Result:
    """Exit code and output for a finished run."""
    err = [*notes, *secret_lines, *(format_hit(h) for h in hits)]
    if hits:
        err.append(
            f"public-check: {len(hits)} line(s) carry machine/system details; use ~, <home>, example.com."
        )
    if hits or secret_lines:
        return Result(rc=1, err=tuple(err))
    return Result(rc=0, out=(f"public-check: ok ({mode.value})",), err=tuple(err))

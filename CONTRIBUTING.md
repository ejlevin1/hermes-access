# Contributing

- Install hooks once per clone: `lefthook install` (pre-commit runs the shell policy guard and ruff).
- Keep the repo free of secrets and machine details (see `AGENTS.md` rule 1).
- release-please owns versions, tags and CHANGELOG.md; write Conventional Commits (feat/fix make releases); never edit a version, the CHANGELOG, `.release-please-manifest.json` or `plugin/plugin.yaml`'s version lines by hand. See `docs/RELEASING.md`.
- `uv sync --all-packages && uv run pytest -q && uv run ruff check` must pass.

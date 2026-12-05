# Contributing

- Install hooks once per clone: `lefthook install` (pre-commit runs the shell policy guard and ruff).
- Keep the repo free of secrets and machine details (see `AGENTS.md` rule 1).
- Conventional Commits; versions come from tags.
- `uv sync --all-packages && uv run pytest -q && uv run ruff check` must pass.

# AGENTS.md: hard rules for this repo

This repository is PUBLIC.

1. **No secrets, no machine details.** Write paths as `~/...` or `<home>/...`, never an absolute home path. Hosts
   are `example.com`. No hostnames, private IPs, real emails (use `*@example.com`) or install hashes. Redact
   captured evidence (command output, tracebacks) before committing. Until `./hacdev public-check` exists, run the
   maintainer's public-check script on staged files before every commit; afterwards run
   `./hacdev public-check --staged`.
2. **Generic examples only:** profiles `assistant`, `household`, `guest-helper`; boards `main`, `ops`; users
   `alice@example.com`, `bob@example.com`.
3. **Scripts: Python (uv + Typer) behind thin entrypoints; see repo-patterns.yaml and the repo-patterns skill.**
   No shell logic anywhere. Repo tooling lives in `tools/` (its own uv project) behind `./hacdev`.
4. **Code: python-house-style.** Each package is `src/<pkg>/` with `domain/`, `services/`, `ports.py`, `adapters/`,
   `cli/` (CLI package only) and `app.py` (composition root, the only place that reads environment or config
   files). Typed models only (pydantic at parse edges, frozen slots dataclasses in the hot path), no raw dicts
   between functions, basedpyright strict, ruff, import-linter layers, functions <= 50 statements, modules <= 400
   lines, one exception base per package, module loggers, no `print` outside `cli/`.
5. **Dependency direction:** `cli -> admin -> client` and `plugin -> admin -> client`. The client never imports
   admin, cli or plugin. Models and schemas live only in the client package.
6. **Tests first.** Services are tested against in-memory fakes of every port; adapters get thin integration tests;
   new snapshot sources/sinks must pass the shared contract kit. Performance targets are tests (`-m perf`).
7. **Commits follow Conventional Commits 1.0** (`feat`, `fix`, `docs`, `refactor`, `perf`, `test`, `build`, `ci`,
   `chore`, `revert`; `!` for breaking). Release-please owns versions, tags and CHANGELOG.md (feat/fix make releases); never edit a version, the CHANGELOG, `.release-please-manifest.json` or any `# x-release-please-version` line (package versions, internal `==` pins) by hand (`docs/RELEASING.md`).
8. **Security model:** deny by default; explicit forbid beats permit; user facts (roles, memberships, attributes)
   come only from the store and verified identity, never from the calling app; unknown snapshot version = keep the
   last good one and fail closed.

Commands: `uv sync --all-packages`, `uv run pytest -q`, `uv run ruff check`, `./hacdev --help`.

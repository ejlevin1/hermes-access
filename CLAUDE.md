# CLAUDE.md

Read and follow `AGENTS.md` (repo hard rules). Scripts: Python (uv + Typer) behind thin entrypoints; see
repo-patterns.yaml and the repo-patterns skill. Code: python-house-style.

Releases: release-please owns versions, tags and CHANGELOG.md; write Conventional Commits (feat/fix make releases); never edit a version, the CHANGELOG, `.release-please-manifest.json` or `plugin/plugin.yaml`'s version lines by hand. See `docs/RELEASING.md`.

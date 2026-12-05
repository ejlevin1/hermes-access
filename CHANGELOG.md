# Changelog

## 0.1.0 - 2026-12-04

First release: client (Cedar decisions on a published snapshot), admin (store, validation, impact, publish), CLI and headless plugin.

- Add `./hacdev public-check` (--staged, --range, --all, --history, --pre-push) and `./hacdev install-gitleaks` (sha256-verified); lefthook pre-commit/pre-push hooks and a CI `public-check` job.
- Add the `hermes-access-client` runtime: `AccessClient` (Cedar RBAC+ABAC over a published snapshot, role index, decision cache, `allowed()` memo), a file snapshot source that reloads on change and fails closed, Cloudflare Access identity-group lookup, and in-memory fakes for tests.
- hermes-access-admin: SQLite store (WAL, one audited transaction per change, schema-version guard, 0600), Hermes inventory sync, offline manifest/policy/snapshot validation, policy tests that gate every change, impact reports, atomic 0600 snapshot publishing and `AdminService` with `doctor` and `audit`.
- hermes-access-cli: the `hermes-access` command (Typer) over `AdminApi`: config, sync, user/group/role, profile/board, policy (incl. test), app, check, validate (incl. offline manifest), impact, audit, publish, doctor, version; `--dry-run` never writes, `--format json`, exit codes 0/1/2, `config init` writes relative paths with mode 0600.

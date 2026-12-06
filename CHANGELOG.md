# Changelog

## [0.1.2](https://github.com/ejlevin1/hermes-access/compare/v0.1.1...v0.1.2) (2026-12-06)


### Features

* **release:** versions, tags and the changelog come from release-please ([addf00d](https://github.com/ejlevin1/hermes-access/commit/addf00de7466f161b73ee89a0dcedd08a0411db0))


### Bug Fixes

* **release:** keep plugin.yaml admin range and use the generic updater only ([779e55c](https://github.com/ejlevin1/hermes-access/commit/779e55c3ac2f983e2dee7a2b9b737bc8c1478861))

## 0.1.0 - 2026-12-04

First release: client (Cedar decisions on a published snapshot), admin (store, validation, impact, publish), CLI and headless plugin.

- Add `./hacdev public-check` (--staged, --range, --all, --history, --pre-push) and `./hacdev install-gitleaks` (sha256-verified); lefthook pre-commit/pre-push hooks and a CI `public-check` job.
- Add the `hermes-access-client` runtime: `AccessClient` (Cedar RBAC+ABAC over a published snapshot, role index, decision cache, `allowed()` memo), a file snapshot source that reloads on change and fails closed, Cloudflare Access identity-group lookup, and in-memory fakes for tests.
- hermes-access-admin: SQLite store (WAL, one audited transaction per change, schema-version guard, 0600), Hermes inventory sync, offline manifest/policy/snapshot validation, policy tests that gate every change, impact reports, atomic 0600 snapshot publishing and `AdminService` with `doctor` and `audit`.
- hermes-access-cli: the `hermes-access` command (Typer) over `AdminApi`: config, sync, user/group/role, profile/board, policy (incl. test), app, check, validate (incl. offline manifest), impact, audit, publish, doctor, version; `--dry-run` never writes, `--format json`, exit codes 0/1/2, `config init` writes relative paths with mode 0600.

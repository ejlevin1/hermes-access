# Changelog

## [0.1.6](https://github.com/ejlevin1/hermes-access/compare/v0.1.5...v0.1.6) (2026-12-06)


### Bug Fixes

* **portal:** read the host env file from ~/.hermes/hermes-access-portal.env ([#9](https://github.com/ejlevin1/hermes-access/issues/9)) ([b49ee7f](https://github.com/ejlevin1/hermes-access/commit/b49ee7f19625171d0a3b764c9058d26cea3ad0eb))

## [0.1.5](https://github.com/ejlevin1/hermes-access/compare/v0.1.4...v0.1.5) (2026-12-06)


### Bug Fixes

* **plugin:** wire the /access/v1 API in the production composition root ([#7](https://github.com/ejlevin1/hermes-access/issues/7)) ([4e5299e](https://github.com/ejlevin1/hermes-access/commit/4e5299e0f3feabe1ed238551b4ecbc1a511ac615))

## [0.1.4](https://github.com/ejlevin1/hermes-access/compare/v0.1.3...v0.1.4) (2026-12-06)


### Bug Fixes

* **packaging:** ship every package at one version with exact internal pins ([#4](https://github.com/ejlevin1/hermes-access/issues/4)) ([a6209bc](https://github.com/ejlevin1/hermes-access/commit/a6209bcf2db629fe75fa81ee5ea1c613f7cb3cf1))

## [0.1.3](https://github.com/ejlevin1/hermes-access/compare/v0.1.2...v0.1.3) (2026-12-06)


### Features

* **admin:** add the store v2, API and plugin contract with stubs ([c1877c3](https://github.com/ejlevin1/hermes-access/commit/c1877c3408bc2896497b70bc871cc1884054fbe2))
* **admin:** implement grant policies, landing links and the Entra group sync ([cb6e058](https://github.com/ejlevin1/hermes-access/commit/cb6e05801dd8a3a13bc2340eaf1724c3030c6100))
* **admin:** implement store v2 persistence, ownership guard, users and Default roles ([c2fabbe](https://github.com/ejlevin1/hermes-access/commit/c2fabbe932750a8baebf29a3ee9a3c1457f84dfd))
* **cli:** add defaults, link, user state/provision, grant and entra commands and agent tools ([aa4b818](https://github.com/ejlevin1/hermes-access/commit/aa4b818092bdbe39f0768d47cccf5741cda05ce4))
* **plugin:** serve the /access/v1 API on the Hermes gateway ([98eabd9](https://github.com/ejlevin1/hermes-access/commit/98eabd976c00025a89ff49b53258c1df4f25a4bf))


### Bug Fixes

* **cli:** validate manifest accepts manifest v2 ([5d8db87](https://github.com/ejlevin1/hermes-access/commit/5d8db879cc32a0ac6023e87f68a58a25892d2e5d))
* **plugin:** add cryptography to plugin.yaml python_dependencies; test: CLI wiring tests ([44e6144](https://github.com/ejlevin1/hermes-access/commit/44e61446164fcbf1e98971275b18eed05087cb0a))
* **plugin:** key the API failed-auth limiter per caller, count only 401s ([f9aceb4](https://github.com/ejlevin1/hermes-access/commit/f9aceb4f1832d7da11b55b563dcb1e584ad41cac))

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

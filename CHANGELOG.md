# Changelog

## [0.1.9](https://github.com/ejlevin1/hermes-access/compare/v0.1.8...v0.1.9) (2027-01-01)


### Features

* **bld_01a2b70d-6ba9-7eb5-815a-7b5588100d10:** w103d: hermes-access opts into devx managed tests ([c695a94](https://github.com/ejlevin1/hermes-access/commit/c695a94d111cc1e809540a8981e0ad6b57579a04)), closes [#22](https://github.com/ejlevin1/hermes-access/issues/22)
* **o1-managed-optin:** hermes-access managed tests opt-in: select wrapper over both pytest runs, ([7cc6e75](https://github.com/ejlevin1/hermes-access/commit/7cc6e7591ef073fef35a707451023d11e001faf2)), closes [#22](https://github.com/ejlevin1/hermes-access/issues/22)
* **tests:** opt into devx managed tests with a select wrapper over both pytest runs ([1412748](https://github.com/ejlevin1/hermes-access/commit/141274840fae104ba176d0edd9b10703148fec33)), closes [#22](https://github.com/ejlevin1/hermes-access/issues/22)
* **tests:** opt into devx managed tests with a select wrapper over both pytest runs ([ddde8b0](https://github.com/ejlevin1/hermes-access/commit/ddde8b09ca8294fdfa2cb0d0de653f6d9471a243)), closes [#22](https://github.com/ejlevin1/hermes-access/issues/22)


### Bug Fixes

* **bld_01a2ac0e-ae9a-71d4-bb53-4b7d5f2d1441:** w80a-hermes-access-mtime-18: FileSnapshotSource sees ([339d2a7](https://github.com/ejlevin1/hermes-access/commit/339d2a71dda8f4e54de4004eba3f4e69069dbacc)), closes [#18](https://github.com/ejlevin1/hermes-access/issues/18)
* **bld_01a2b652-e1f7-74ca-82b6-d143d2627b88:** w116p-hermes-access-219-proof: FileSnapshotSource ([a101b1e](https://github.com/ejlevin1/hermes-access/commit/a101b1e6171e9c8fb8682fa954851aafb43f475b)), closes [#19](https://github.com/ejlevin1/hermes-access/issues/19)
* **client:** detect same-size in-place rewrite within one mtime tick ([d868863](https://github.com/ejlevin1/hermes-access/commit/d868863a0b7973bb219fd7d6b58e7d5dc3969f54)), closes [#18](https://github.com/ejlevin1/hermes-access/issues/18)
* **client:** end the content recheck once the file's mtime is older than the window ([fe3e6f2](https://github.com/ejlevin1/hermes-access/commit/fe3e6f2a93ae5aa6447742e9c4aa16bc65b94857)), closes [#18](https://github.com/ejlevin1/hermes-access/issues/18)
* **client:** take file source read time from the injected clock ([cc6c71f](https://github.com/ejlevin1/hermes-access/commit/cc6c71f0e33d9fbb448f2d8de39cbc924237ce61)), closes [#19](https://github.com/ejlevin1/hermes-access/issues/19)
* **f1-change-detect:** current() also detects a same-size, same-inode rewrite within one mtime ([cad65d8](https://github.com/ejlevin1/hermes-access/commit/cad65d8c030fdc1c729050d6e19fc5527de22213)), closes [#18](https://github.com/ejlevin1/hermes-access/issues/18)
* **f1-recent-window-clock:** _read_at_ns comes from the injected clock; a future mtime does not ([af9ac23](https://github.com/ejlevin1/hermes-access/commit/af9ac236f0cdfd7360832743ec4b5f4be3e8bc88)), closes [#19](https://github.com/ejlevin1/hermes-access/issues/19)
* **tests:** declare the selection input of the unit step ([4509453](https://github.com/ejlevin1/hermes-access/commit/45094537dc0db2d305a463a942cfa147e11983c1)), closes [#22](https://github.com/ejlevin1/hermes-access/issues/22)

## [0.1.8](https://github.com/ejlevin1/hermes-access/compare/v0.1.7...v0.1.8) (2026-12-07)


### Features

* **portal:** Log out link in the app bar from GET /api/me/session ([a8880d4](https://github.com/ejlevin1/hermes-access/commit/a8880d4df24111c87ece6c0dfdba915367ac1941))

## [0.1.7](https://github.com/ejlevin1/hermes-access/compare/v0.1.6...v0.1.7) (2026-12-06)


### Features

* **portal:** add the app shell, routes, stub pages, ChangeFlow and EntityPicker ([20b79c6](https://github.com/ejlevin1/hermes-access/commit/20b79c6d697d60c3a2947f80300bbc5d33b26f37))
* **portal:** add the Apps, Check access and Audit admin pages ([c5e9bd6](https://github.com/ejlevin1/hermes-access/commit/c5e9bd6779ae5560497b2a888ed7045a4a7f966e))
* **portal:** add the Grants and Links admin pages ([c5e5503](https://github.com/ejlevin1/hermes-access/commit/c5e5503a90f6b7ac1cd1b505e8db506493c54b48))
* **portal:** add the hermes-access-portal BFF skeleton ([b698deb](https://github.com/ejlevin1/hermes-access/commit/b698deb6f262fd5fd53000b2564b6a4c936d9e1a))
* **portal:** add the web app tooling, API client and shared test utilities ([7229a72](https://github.com/ejlevin1/hermes-access/commit/7229a7229fda6ddab694b06d475cf909d0dc913b))
* **portal:** build the landing page with app cards, stale banner and retry ([25ece97](https://github.com/ejlevin1/hermes-access/commit/25ece971a0498c8445c5d753a6af3001ab2b2914))
* **portal:** build the portal image, run it from a digest-pinned release tag ([257cf5d](https://github.com/ejlevin1/hermes-access/commit/257cf5dd19e085acf6073207e2e16c8101d075bc))
* **portal:** build the Users, Roles, Groups and Default roles pages ([4562cba](https://github.com/ejlevin1/hermes-access/commit/4562cba0dcd7877da27c60211263be6c7e8c653c))
* **portal:** implement the BFF proxy, landing, Entra sync, JWT verifier and static site ([f956c76](https://github.com/ejlevin1/hermes-access/commit/f956c76781d12f9da6068c8a321124e3a3b829ed))
* **portal:** run the Entra sync scheduler and drain landing in the app lifespan ([56c3299](https://github.com/ejlevin1/hermes-access/commit/56c329963ceb20dc3af4003629f2091fcdac9e79))


### Bug Fixes

* **portal:** settle dialog before change-preview docs shot; fakes use user_id; drop dead landing assertion ([475f38a](https://github.com/ejlevin1/hermes-access/commit/475f38aaa6bda6aa23414fae416b0fc45298333b))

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

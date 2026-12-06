# Releasing

GitHub owns the version, the tag and `CHANGELOG.md` ([release-please](https://github.com/googleapis/release-please),
manifest mode). All packages (`hermes-access-client`, `-admin`, `-cli` and the plugin) share one lockstep version.

## Lockstep versions and exact internal pins

Every package declares a static `version = "X.Y.Z" # x-release-please-version`, and every dependency between them is an
exact pin on its own annotated line (`"hermes-access-client==X.Y.Z", # x-release-please-version`): admin -> client,
cli -> admin + client, plugin -> admin + client (`plugin/pyproject.toml` and `plugin/plugin.yaml`). Ranges are not
allowed: a range let a gateway's stale lock keep client/admin 0.1.1 under plugin 0.1.3 (`No module named
'hermes_access_client.domain.api_settings'`). Each of those files is a `generic` release-please extra-file. `./hacdev release-config-check` enforces all of
it, and that `uv.lock` on `main` locks every package at the manifest version.

## uv.lock on the release PR

`uv.lock` is not an extra-file. release-please's `toml` updater did not apply the per-package
`$.package[?(@.name=='<name>')].version` entries on the v0.1.4 release PR: the lock stayed at 0.1.3, `uv sync
--locked` failed, and the lock had to be pushed by hand. Instead, the `release-pr-lock` job in
`release-please.yml` runs whenever release-please created or updated the release PR (`prs_created`): it checks
out the PR branch (`headBranchName` of the `pr` output) and runs `./hacdev release-pr-lock`, which runs `uv
lock` and, only if `uv.lock` changed, commits just that file as `github-actions[bot]` and pushes it to the
branch. It uses the default token, as release-please does, with `contents: write` only. When release-please
rewrites the PR it force-pushes the branch from `main`, so the next run re-locks again; when it leaves the PR
alone, the earlier lock commit stays. `release-config-check` requires the job and rejects `uv.lock`
extra-files.

## The flow

1. Land work on `main` with [Conventional Commits](https://www.conventionalcommits.org/). `feat` and `fix` (also
   `perf`, `revert`, `deps`) appear in the changelog and make a release; `docs`, `test`, `ci`, `chore`, `refactor`,
   `build`, `style` do not.
2. `release-please.yml` runs on every push to `main` and opens (or updates) a release PR titled
   `chore(release): vX.Y.Z` with the next version, the `CHANGELOG.md` entry, and every package version and
   internal `==X.Y.Z` pin bumped together. In the same run, the `release-pr-lock` job adds a
   `chore(release): sync uv.lock with the release versions` commit to the PR branch (see above).
3. Merge the release PR. release-please creates the tag `vX.Y.Z` and the GitHub Release.
4. In the same run, the `publish` job dispatches `release.yml` for that tag
   (`gh workflow run release.yml --ref vX.Y.Z -f tag=vX.Y.Z`).
5. `release.yml` builds the three packages, runs `./hacdev release-check`, then three publish jobs run in order,
   each from its own protected environment: `pypi` (client), `pypi-admin`, `pypi-cli`. Each uses PyPI trusted
   publishing (workflow `release.yml` + that environment).

## Why publishing is a workflow_dispatch

A tag or Release created with the default `GITHUB_TOKEN` starts no `on: push: tags` or `on: release` workflow
(GitHub suppresses it to avoid loops), but `workflow_dispatch` is allowed. `release.yml` also cannot be a
`workflow_call`: PyPI matches the caller workflow, which would need new trusted publishers. Dispatching keeps
`release.yml` the top-level workflow, so the existing publishers keep working.

## The release PR needs a dispatched CI run

A PR opened with the default token triggers no `pull_request` workflows. Run CI on the release PR branch by hand:

    gh workflow run ci.yml --ref <release-pr-branch>

`ci.yml` keeps its `workflow_dispatch` trigger for this. Dispatch it after the `release-pr-lock` job has
finished (its uv.lock push, made with the same token, starts no CI either), or `uv sync --locked` fails.

## By-hand fallback

For an existing tag whose publish run failed or never started:

    gh workflow run release.yml --ref vX.Y.Z -f tag=vX.Y.Z

Pushing a `v*` tag by hand also still triggers `release.yml`. Re-running is safe; PyPI refuses files it already has.

## What bumps what (before 1.0)

Config: `bump-minor-pre-major` and `bump-patch-for-minor-pre-major`.

| Commit | Bump while 0.x |
|---|---|
| `fix`, `perf`, ... | patch |
| `feat` | patch |
| breaking (`!` / `BREAKING CHANGE`) | minor |

After 1.0 the usual rules apply (feat = minor, breaking = major).

## Never by hand

Do not edit a version, `CHANGELOG.md`, `.release-please-manifest.json` or any `# x-release-please-version` line
(package versions, internal pins, `plugin/plugin.yaml`), and do not create tags. Fix the commit history going forward instead.
`./hacdev release-config-check` verifies the wiring.

# Releasing

GitHub owns the version, the tag and `CHANGELOG.md` ([release-please](https://github.com/googleapis/release-please),
manifest mode). The three packages (`hermes-access-client`, `-admin`, `-cli`) share one lockstep version.

## The flow

1. Land work on `main` with [Conventional Commits](https://www.conventionalcommits.org/). `feat` and `fix` (also
   `perf`, `revert`, `deps`) appear in the changelog and make a release; `docs`, `test`, `ci`, `chore`, `refactor`,
   `build`, `style` do not.
2. `release-please.yml` runs on every push to `main` and opens (or updates) a release PR titled
   `chore(release): vX.Y.Z` with the next version, the `CHANGELOG.md` entry, and the `plugin/plugin.yaml` version
   and `hermes-access-admin==X.Y.Z` pin.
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

`ci.yml` keeps its `workflow_dispatch` trigger for this.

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

Do not edit a version, `CHANGELOG.md`, `.release-please-manifest.json` or the version lines in
`plugin/plugin.yaml`, and do not create tags. Fix the commit history going forward instead.
`./hacdev release-config-check` verifies the wiring.

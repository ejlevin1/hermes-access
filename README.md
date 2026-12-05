# hermes-access

Shared role- and attribute-based access control (RBAC + ABAC) for apps built on [Hermes Agent](https://github.com/NousResearch/hermes-agent).

One place answers "who may see or use which agent profiles, boards and app features", for every Hermes app on a host:

- **`hermes-access-client`**: read-only package apps embed to make decisions (fast, in-process).
- **`hermes-access-admin`**: the single writer: store, validation, impact reports, snapshot publishing, audit.
- **`hermes-access-cli`**: the `hermes-access` command for operators and CI validation.
- **`plugin/`**: a headless Hermes plugin exposing opt-in agent tools for management.

Status: early development. Nothing is published yet.

## Development

```sh
uv sync --all-packages
uv run pytest -q
./hacdev --help        # repo tooling (tools/ project)
```

See `AGENTS.md` for the repo's rules. License: MIT.

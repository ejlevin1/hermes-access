# Configuration

One YAML file, Settings v1, shared by the client, admin, CLI and plugin. Unknown keys are rejected (`extra: forbid`).
Create one with `hermes-access config init`; check it with `hermes-access config validate` or
`hermes-access validate config <path>`. A complete example:
[`examples/hermes-access-control.example.yaml`](../examples/hermes-access-control.example.yaml).

## Settings

| Key | Default | Meaning |
| --- | --- | --- |
| `v` | `1` | Settings version; a newer value is an error. |
| `store.path` | required | The admin's SQLite database (only the admin and CLI open it; clients never do). |
| `snapshot.sinks` | required, at least one | Where `publish` writes: `[{kind: file, path}]`. |
| `snapshot.source` | required | Where clients read: `{kind: file, path}`. Normally one of the sinks. |
| `inventory.hermes_home` | `~/.hermes` | The Hermes install whose `profiles/` and `kanban/boards/` `sync` inventories. |
| `tools.profiles` | `[]` | Hermes profiles that get the plugin's agent tools (see [plugin.md](plugin.md)). |
| `audit.log_denials` | `sample` | Client denial logging: `none`, `sample` or `all`. |

`kind` selects the location type. `file` is implemented. `redis` is reserved (it parses, no adapter ships in 0.1) and
takes `url_env` (the NAME of an environment variable that holds the URL) and an optional `key`.

## Search order

`from_config(path=None, app=...)` and the CLI look for the file in this order and use the first that applies:

1. an explicit path (`from_config(path)`, `hermes-access --config <path>`);
2. `HERMES_ACCESS_CONFIG`;
3. `$HERMES_REAL_HOME/.hermes/hermes-access-control.yaml`;
4. `<pwd home>/.hermes/hermes-access-control.yaml`.

An explicit path or `HERMES_ACCESS_CONFIG` is the only candidate when set (no fallthrough). `from_config` is the only
place the client reads the environment.

## Path rules

- **Relative paths** resolve against the directory of the config FILE, not the working directory
  (`store.path: ./data/access.db` next to `~/.hermes/hermes-access-control.yaml` is `~/.hermes/data/access.db`).
- **`~`** expands to `HERMES_REAL_HOME` when set, else the pwd home. Hermes may run apps with a profile-scoped
  `HOME`; `HERMES_REAL_HOME` points at the real one.
- Write no absolute machine paths in files you share.

## Permissions and secrets

- The config file, the store and the published snapshot are mode **0600**. `config init` writes 0600;
  `validate config` and `doctor` report any other mode.
- The file holds no secrets. Anything secret (a future Redis URL) is named by an environment variable
  (`url_env`) and read from the environment only; never put a value in the file.

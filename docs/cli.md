# CLI reference

`hermes-access [--config PATH] <command>`. Install with `uv tool install hermes-access-cli`. `--config` selects the
[config file](config.md). Commands that read output accept `--format text|json`; every write accepts `--dry-run`
(report impact and policy tests, write nothing) and `--reason TEXT` (kept in the audit log). Writes also take `--override-owner REASON`, the audited break-glass for
rows another owner manages ([ownership.md](ownership.md)). Writes are made as
actor `cli:<os user>`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success. A **denied** `check` is a normal answer and exits 0. |
| 1 | The operation ran and failed: a policy test failed, a write was refused, validation or `doctor` found problems, or the admin/client raised an error. |
| 2 | Usage or configuration error (bad arguments, missing or invalid config, unreadable input). |

Errors print one `error: ...` line on stderr.

## Commands

| Command | Example |
| --- | --- |
| `config init [--config P] [--force]` | `hermes-access config init` writes a v1 file (relative paths, 0600). |
| `config show` | `hermes-access config show --format json` prints settings with resolved absolute paths. |
| `config validate` | `hermes-access config validate` checks parse, writable paths and mode 0600. |
| `sync` | `hermes-access sync` adds or removes profiles and boards found under the Hermes home. |
| `user\|group\|role list` / `show ID` | `hermes-access user show alice@example.com` |
| `user\|group\|role assign ID --role R --group G` | `hermes-access user assign alice@example.com --role household --reason "family"` |
| `user\|group\|role remove ID --role R --group G` | `hermes-access group remove local:staff --role household --dry-run` |
| `profile\|board list` / `show ID` | `hermes-access board show ops` |
| `profile\|board set-attr ID NAME VALUE` | `hermes-access profile set-attr guest-helper risk high` (`VALUE`: JSON literal or plain string) |
| `profile\|board unset-attr ID NAME` | `hermes-access profile unset-attr guest-helper description` |
| `policy list` / `show ID` | `hermes-access policy show household-view` |
| `policy add ID (--file F \| --text T) [--owner O]` | `hermes-access policy add household-view --file household.cedar --dry-run` (`--owner` is `admin` or `app:<registered app>`) |
| `policy enable\|disable\|remove ID` | `hermes-access policy disable household-view --reason "paused"` |
| `policy test [--id ID]` | `hermes-access policy test` runs the apps' manifest tests; exit 1 if one fails. |
| `user state EMAIL invited\|active\|disabled` | `hermes-access user state bob@example.com disabled --reason "left"` (disabled = denied on the next check) |
| `user provision EMAIL [--name N] [--invited]` | `hermes-access user provision bob@example.com --invited` |
| `defaults show` / `set [ROLE]...` / `apply-all` | `hermes-access defaults set household` (applied once per new user, not retroactive); `apply-all` adds missing default edges to every non-disabled user |
| `link list` / `add ID --title T --url U [--icon I] [--description D] [--role R]... [--position N]` / `remove ID` | `hermes-access link add wiki --title Wiki --url https://wiki.example.com/ --role household` (no `--role` = everyone) |
| `grant add --principal user:EMAIL\|group:ID\|role:ID --action A (--profile P \| --board B \| --any-profile \| --any-board) [--forbid] [--id ID]` | `hermes-access grant add --principal role:household --action profile.view --profile household` |
| `entra sync EMAIL [--group ID=NAME]...` | `hermes-access entra sync alice@example.com --group 00000000-0000-0000-0000-000000000001=Staff` (no `--group` clears) |
| `config validate-api [PATH]` | Checks `hermes-access-api.yaml` parses and is mode 0600; never reads the token. |
| `app register MANIFEST` | `hermes-access app register examples/manifests/example-app.json --dry-run` |
| `app list` / `show NAME` / `remove NAME` | `hermes-access app remove example-app --reason "retired"` (also removes its policies) |
| `check EMAIL ACTION RESOURCE [--group G] [--groups-unknown] [--ctx k=v]` | `hermes-access check alice@example.com profile.view profile:household --group local:staff` |
| `impact CHANGE_FILE` | `hermes-access impact change.yaml` reports who would gain or lose what (writes nothing). |
| `audit [--since 7d\|12h\|30m\|DATE] [--who ACTOR]` | `hermes-access audit --since 7d` |
| `publish` | `hermes-access publish` writes the snapshot to every sink. |
| `doctor` | `hermes-access doctor` checks store, schema, policies, sinks, snapshot freshness and modes. |
| `validate config PATH` | `hermes-access validate config ~/.hermes/hermes-access-control.yaml` |
| `validate policies PATH` | `hermes-access validate policies policies.json` type-checks `[{id, text}]` against the Hermes schema. |
| `validate snapshot PATH` | `hermes-access validate snapshot access-snapshot.json` |
| `validate manifest PATH [--offline]` | `uvx hermes-access-cli==X.Y validate manifest access/manifest.json --offline` |
| `version [--short]` | `hermes-access version` |

Notes:

- `ACTION` is `Hermes::Action::"profile.view"` or `profile.view`; `RESOURCE` is `Hermes::Profile::"assistant"` or
  `profile:assistant`. `check` always adds context `client=cli` and `app=hermes-access`.
- A user id is a lower-case email; a group id is an Entra GUID or `local:<name>`.
- `impact` takes a JSON/YAML `ChangeSet` (the same model the admin applies).
- `app register` takes a [manifest v1](manifest-v1.md) or [v2](manifest-v2.md) file.
- Every applied change republishes the snapshot; `publish` forces it.

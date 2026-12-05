# hermes-access-client

Read-only client for hermes-access: fast in-process RBAC/ABAC decisions (Cedar) for Hermes apps over a published
snapshot. It also owns the models, the bundled `Hermes::` schema and the JSON Schemas.

```python
from hermes_access_client import from_config

access = from_config(app="example-app")
```

Documentation: see the [root README](../../README.md), [architecture](../../docs/ARCHITECTURE.md) and
[snapshot format](../../docs/snapshot-v1.md). Part of hermes-access. License: MIT.

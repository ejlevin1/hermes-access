# Spike: Cedar namespaces — can an app action be `memberOf` a `Hermes::Action`?

Question (build hacc1, contract lane): in ONE merged schema, can `ExampleApp::Action::"feature.use"` be declared
`in [Hermes::Action::"profile.view"]`, and does a policy written on the Hermes action then cover the app action?

## Answer

**Yes, but only for policies that use `action in` (not `==`), and the parent link has a cost.**

1. The merged schema (bundled `Hermes::` schema + an app fragment whose action names a `Hermes::Action` parent)
   parses and validates in cedarpy 4.12.2.
2. `permit(principal, action in Hermes::Action::"profile.view", resource is ExampleApp::Feature);` allows
   `ExampleApp::Action::"feature.use"`; a `forbid` written with `action in Hermes::Action::"profile.view"` also
   covers it (forbid beats permit across namespaces).
3. `action == Hermes::Action::"profile.view"` does NOT cover the app action (equality is not hierarchy), and the
   validator even rejects such a policy combined with an app resource type (`profile.view` itself never applies to
   `ExampleApp::Feature`).
4. **Cost:** once an app action is a child of `profile.view`, every existing Hermes policy written as
   `action in Hermes::Action::"profile.view"` with an unguarded `resource` is now also type-checked against the app's
   resource types, so a policy that reads `resource.tags` fails validation
   (`attribute tags on entity type ExampleApp::Feature not found`). Registering an app could thus invalidate admin
   policies that were valid before.

## Decision for 0.1 (recommended pattern)

Apps do **not** parent their actions under `Hermes::` actions. An app that gates a feature behind a profile:

1. checks the Hermes action first: `is_authorized(Request(action=ActionRef("Hermes", "profile.view"),
   resource=EntityRef("Hermes::Profile", "<profile>"), ...))`;
2. then checks its own action: `ActionRef("ExampleApp", "feature.use")` on its own resource.

Both must allow. Admin policies on Hermes actions keep their meaning, app policies stay inside the app's namespace,
and registering an app never changes how Hermes policies type-check. (The validator lane may reject a manifest
action whose `in [...]` names a `Hermes::Action`, or accept it with a warning; the client does not depend on either.)

## Evidence

Runnable with the workspace environment (`uv sync --all-packages`, then `uv run python spike.py`):

```python
import json

import cedarpy

from hermes_access_client.domain.hermes_schema import merged_schema

FRAGMENT = """
namespace ExampleApp {
  entity Feature;
  action "feature.use" in [Hermes::Action::"profile.view"]
    appliesTo { principal: [Hermes::User], resource: [Feature], context: Hermes::Context };
}
"""
SCHEMA = merged_schema((FRAGMENT,))
POLICIES = {
    "in-hermes-action": 'permit(principal, action in Hermes::Action::"profile.view", resource is ExampleApp::Feature);',
    "eq-hermes-action": 'permit(principal, action == Hermes::Action::"profile.view", resource is ExampleApp::Feature);',
    "forbid-in-hermes": 'forbid(principal, action in Hermes::Action::"profile.view", resource) '
    'when { context.client == "telegram" };',
}
ENTITIES = json.dumps(
    [
        {
            "uid": {"type": "Hermes::User", "id": "alice@example.com"},
            "attrs": {"email": "alice@example.com", "attrs": []},
            "parents": [],
        },
        {"uid": {"type": "ExampleApp::Feature", "id": "export"}, "attrs": {}, "parents": []},
    ]
)

print("schema parses:", bool(cedarpy.Schema.from_str(SCHEMA)))
for pid, text in POLICIES.items():
    print(f"validate {pid}:", cedarpy.validate_policies(text, SCHEMA).validation_passed)


def decide(policy_ids: list[str], client: str) -> None:
    text = "\n".join(POLICIES[p] for p in policy_ids)
    request = {
        "principal": 'Hermes::User::"alice@example.com"',
        "action": 'ExampleApp::Action::"feature.use"',
        "resource": 'ExampleApp::Feature::"export"',
        "context": {"client": client, "app": "example-app"},
    }
    result = cedarpy.is_authorized(request, text, ENTITIES, SCHEMA)
    names = {f"policy{i}": p for i, p in enumerate(policy_ids)}
    reasons = [names[r] for r in result.diagnostics.reasons]
    print(f"{'+'.join(policy_ids)} client={client}: allowed={result.allowed} reasons={reasons}")


decide(["in-hermes-action"], "web")
decide(["eq-hermes-action"], "web")
decide(["in-hermes-action", "forbid-in-hermes"], "telegram")
typical = 'permit(principal, action in Hermes::Action::"profile.view", resource) when { resource.tags.contains("home") };'
r = cedarpy.validate_policies(typical, SCHEMA)
print("validate typical-profile-policy-with-in:", r.validation_passed, [e.error[:90] for e in r.errors])
```

Output (cedarpy 4.12.2, Python 3.14; nothing machine-specific in it):

```text
schema parses: True
validate in-hermes-action: True
validate eq-hermes-action: False
validate forbid-in-hermes: True
in-hermes-action client=web: allowed=True reasons=['in-hermes-action']
eq-hermes-action client=web: allowed=False reasons=[]
in-hermes-action+forbid-in-hermes client=telegram: allowed=False reasons=['forbid-in-hermes']
validate typical-profile-policy-with-in: False ['for policy `policy0`, attribute `tags` on entity type `ExampleApp::Feature` not found']
```

The same merged-schema check runs in the client test suite:
`packages/hermes-access-client/tests/test_hermes_schema.py::test_merged_schema_accepts_app_fragment_with_cross_namespace_action_parent`
and `packages/hermes-access-client/tests/test_cedar_engine.py::test_extra_entities_of_app_namespace`.

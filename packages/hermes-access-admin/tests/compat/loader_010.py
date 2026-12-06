"""Loader run by the PUBLISHED hermes-access-client 0.1.1 (``python -I``): decisions as JSON on stdout.

Usage: loader_010.py <config.yaml> <requests.json>. Only the standard library and the published client.
"""

import json
import sys
from pathlib import Path

from hermes_access_client import ActionRef, EntityRef, Request, from_config

config, requests_file = Path(sys.argv[1]), Path(sys.argv[2])
spec = json.loads(requests_file.read_text())
client = from_config(config, app=spec["app"])
decisions: list[dict[str, object]] = []
allowed: list[list[str]] = []
roles: list[list[str]] = []
for r in spec["requests"]:
    groups = None if r["groups"] is None else frozenset(r["groups"])
    request = Request(
        principal=r["principal"],
        groups=groups,
        action=ActionRef(*r["action"]),
        resource=EntityRef(*r["resource"]),
        context=r["context"],
    )
    d = client.is_authorized(request)
    decisions.append({"allow": d.allow, "reasons": sorted(d.reasons), "generation": d.generation})
for a in spec["allowed"]:
    ids = client.allowed(a["principal"], a["groups"], ActionRef(*a["action"]), a["resource_type"])
    allowed.append(sorted(ids))
roles = [sorted(client.roles_of(p["principal"], p["groups"])) for p in spec["roles"]]
out = {"decisions": decisions, "allowed": allowed, "roles": roles, "generation": client.generation}
sys.stdout.write(json.dumps(out) + "\n")

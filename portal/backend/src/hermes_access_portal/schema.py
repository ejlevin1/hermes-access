"""``python -m hermes_access_portal.schema``: write the BFF JSON Schema to stdout."""

from __future__ import annotations

import sys

from hermes_access_portal.domain.wire_schema import render_bff_schema


def main() -> int:
    """Write ``portal-bff-v1.schema.json`` to stdout (redirect it into ``portal/backend/schema/``)."""
    sys.stdout.write(render_bff_schema())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

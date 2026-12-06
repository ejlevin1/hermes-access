"""Start the real BFF (``build_from_env``) on a free port (``python -m`` is fixed to port 8080)."""

from __future__ import annotations

import argparse

import uvicorn
from hermes_access_portal.app import build_from_env


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    uvicorn.run(build_from_env(), host="127.0.0.1", port=args.port, log_config=None, proxy_headers=False)


if __name__ == "__main__":
    main()

"""``python -m hermes_access_portal``: serve the BFF with uvicorn on 0.0.0.0:8080."""

from __future__ import annotations

from typing import Final

import uvicorn

from hermes_access_portal.app import build_from_env

HOST: Final = "0.0.0.0"
PORT: Final = 8080


def main() -> None:
    """Run the server until interrupted."""
    uvicorn.run(build_from_env(), host=HOST, port=PORT, log_config=None, proxy_headers=False)


if __name__ == "__main__":
    main()

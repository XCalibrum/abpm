# SPDX-License-Identifier: LicenseRef-ABPM
"""``python -m abpm_bridge``: start mostu z konfiguracją ze zmiennych ``ABPM_BRIDGE_*``."""

from __future__ import annotations

import logging
import os
import sys

import uvicorn

from abpm_bridge.app import Config, create_app


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    # httpx loguje pełne adresy, a w nich tokeny webhooków
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        config = Config.from_env(os.environ)
    except ValueError as exc:
        sys.exit(str(exc))
    uvicorn.run(
        create_app(config),
        host=config.host,
        port=config.port,
        access_log=False,  # z tego samego powodu co wyżej
        server_header=False,
        proxy_headers=True,
        forwarded_allow_ips=config.forwarded_allow_ips,
    )


if __name__ == "__main__":
    main()

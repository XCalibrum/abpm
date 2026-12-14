# SPDX-License-Identifier: LicenseRef-ABPM
"""Serwowanie zbudowanego UI przez API (``ABPM_WEB_DIR``): instalacja bez Dockera, jeden proces i jeden port.

Nagłówki są takie same jak w ``frontend/nginx.conf``. Nieznany adres dostaje ``index.html`` (routing po stronie
przeglądarki), ale nie pod ``/api``, gdzie brak trasy ma zostać błędem 404.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

log = logging.getLogger("abpm.web")

CSP = (
    "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
    "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"
)


def mount_web(app: FastAPI, web_dir: Path) -> None:
    root = web_dir.resolve()
    index = root / "index.html"
    if not index.is_file():
        log.warning(
            "ABPM_WEB_DIR wskazuje katalog bez index.html: %s. UI nie jest serwowane.", root
        )
        return

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    async def web(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        file = (root / path).resolve()
        found = file.is_relative_to(root) and file.is_file()
        if not found and path.startswith("assets/"):
            raise HTTPException(status_code=404)
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        return FileResponse(
            file if found else index,
            headers={"Content-Security-Policy": CSP, "Cache-Control": cache},
        )

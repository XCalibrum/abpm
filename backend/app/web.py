# SPDX-License-Identifier: LicenseRef-ABPM
"""Serwowanie zbudowanego UI przez API (``ABPM_WEB_DIR``): instalacja bez Dockera, jeden proces i jeden port.

Nagłówki są takie same jak w ``frontend/nginx.conf``. Nieznany adres dostaje ``index.html`` (routing po stronie
przeglądarki), ale nie pod ``/api``, gdzie brak trasy ma zostać błędem 404.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

from modules import pages

log = logging.getLogger("abpm.web")
#: strona publiczna: jedyny adres, który (za zgodą właściciela strony) można osadzić w ramce
_PUBLIC_PAGE = re.compile(r"^public/page/([A-Za-z0-9_-]{1,100})(/[A-Za-z0-9-]{0,40})?/?$")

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
    async def web(path: str, request: Request) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        file = (root / path).resolve()
        found = file.is_relative_to(root) and file.is_file()
        if not found and path.startswith("assets/"):
            raise HTTPException(status_code=404)
        cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
        csp = CSP
        shared = None if found else _PUBLIC_PAGE.match(path)
        if shared:
            async with request.app.state.container.db.sessionmaker() as s:
                ancestors = await pages.frame_ancestors(s, shared.group(1))
            if ancestors != "'none'":
                csp = CSP.replace("frame-ancestors 'none'", f"frame-ancestors {ancestors}")
                request.state.framed = True
        return FileResponse(
            file if found else index,
            headers={"Content-Security-Policy": csp, "Cache-Control": cache},
        )

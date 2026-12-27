# SPDX-License-Identifier: LicenseRef-ABPM
"""Zależność FastAPI: instalacja dodatków tego węzła (jedna na aplikację)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import Request

from app.deps import get_container
from modules.addons.service import Addons


def addons_of(state: Any) -> Addons:
    if getattr(state, "addons", None) is None:
        state.addons = Addons(Path(state.container.settings.data_dir), lambda: state.container)
    return state.addons  # type: ignore[no-any-return]


def get_addons(request: Request) -> Addons:
    get_container(request)
    return addons_of(request.app.state)

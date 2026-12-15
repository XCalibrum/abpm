# SPDX-License-Identifier: LicenseRef-ABPM
"""A23 — strony użytkownika (komponenty na danych obiektów, udostępnianie). Publiczne API modułu."""

from modules.pages.data import component_data
from modules.pages.models import Page, PageShare, PageVersion
from modules.pages.portable import export_page, import_page
from modules.pages.service import (
    can_view,
    create,
    delete,
    get,
    list_visible,
    publish,
    search,
    set_shares,
    shares_of,
    summary,
    to_dict,
    to_spec,
    update,
    view_for,
)
from modules.pages.spec import Component, PageSpec

__all__ = [
    "Component",
    "Page",
    "PageShare",
    "PageSpec",
    "PageVersion",
    "can_view",
    "component_data",
    "create",
    "delete",
    "export_page",
    "get",
    "import_page",
    "list_visible",
    "publish",
    "search",
    "set_shares",
    "shares_of",
    "summary",
    "to_dict",
    "to_spec",
    "update",
    "view_for",
]

# SPDX-License-Identifier: LicenseRef-ABPM
"""A23 — strony użytkownika (komponenty na danych obiektów, udostępnianie). Publiczne API modułu."""

from modules.pages.cors import PREFIXES as CORS_PREFIXES
from modules.pages.cors import PageCorsMiddleware
from modules.pages.data import component_data
from modules.pages.devices import COOKIE as KIOSK_COOKIE
from modules.pages.devices import list_names as device_names
from modules.pages.models import Page, PageShare, PageVersion
from modules.pages.portable import export_page, import_page, link_imported
from modules.pages.public_api import frame_ancestors
from modules.pages.publication import find as find_publication
from modules.pages.publication import is_public
from modules.pages.service import (
    can_view,
    create,
    delete,
    get,
    linked_processes,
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
from modules.pages.style import clean as clean_css

__all__ = [
    "CORS_PREFIXES",
    "KIOSK_COOKIE",
    "Component",
    "Page",
    "PageCorsMiddleware",
    "PageShare",
    "PageSpec",
    "PageVersion",
    "can_view",
    "clean_css",
    "component_data",
    "create",
    "delete",
    "device_names",
    "export_page",
    "find_publication",
    "frame_ancestors",
    "get",
    "import_page",
    "is_public",
    "link_imported",
    "linked_processes",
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

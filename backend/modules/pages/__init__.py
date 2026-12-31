# SPDX-License-Identifier: LicenseRef-ABPM
"""A23 — strony użytkownika (komponenty na danych obiektów, udostępnianie). Publiczne API modułu."""

from modules.pages.addon_blocks import BLOCKS as ADDON_BLOCKS
from modules.pages.addon_blocks import pages_with as pages_with_addon_item
from modules.pages.cors import PREFIXES as CORS_PREFIXES
from modules.pages.cors import PageCorsMiddleware
from modules.pages.data import component_data
from modules.pages.devices import COOKIE as KIOSK_COOKIE
from modules.pages.devices import DeviceIn, IconIn
from modules.pages.devices import add as add_device
from modules.pages.devices import change as change_device
from modules.pages.devices import get as get_device
from modules.pages.devices import list_names as device_names
from modules.pages.devices import new_code as new_device_code
from modules.pages.devices import overview as device_overview
from modules.pages.devices import revoke as revoke_device
from modules.pages.devices import set_icon as set_app_icon
from modules.pages.guest_port import PageGuests
from modules.pages.models import Page, PageShare, PageVersion
from modules.pages.portable import export_page, import_page, link_imported
from modules.pages.public_api import frame_ancestors, preview_routes
from modules.pages.publication import PublicationIn, is_public
from modules.pages.publication import find as find_publication
from modules.pages.publication import preview as publication_preview
from modules.pages.publication import remove as remove_publication
from modules.pages.publication import rotate as rotate_publication
from modules.pages.publication import save as save_publication
from modules.pages.publication import state as publication_state
from modules.pages.service import (
    DELETE_HOOKS,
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
    "ADDON_BLOCKS",
    "CORS_PREFIXES",
    "DELETE_HOOKS",
    "KIOSK_COOKIE",
    "Component",
    "DeviceIn",
    "IconIn",
    "Page",
    "PageCorsMiddleware",
    "PageGuests",
    "PageShare",
    "PageSpec",
    "PageVersion",
    "PublicationIn",
    "add_device",
    "can_view",
    "change_device",
    "clean_css",
    "component_data",
    "create",
    "delete",
    "device_names",
    "device_overview",
    "export_page",
    "find_publication",
    "frame_ancestors",
    "get",
    "get_device",
    "import_page",
    "is_public",
    "link_imported",
    "linked_processes",
    "list_visible",
    "new_device_code",
    "pages_with_addon_item",
    "preview_routes",
    "publication_preview",
    "publication_state",
    "publish",
    "remove_publication",
    "revoke_device",
    "rotate_publication",
    "save_publication",
    "search",
    "set_app_icon",
    "set_shares",
    "shares_of",
    "summary",
    "to_dict",
    "to_spec",
    "update",
    "view_for",
]

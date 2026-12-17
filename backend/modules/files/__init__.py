# SPDX-License-Identifier: LicenseRef-ABPM
"""A25 — magazyn plików (bajty z typem zawartości). Publiczne API modułu."""

from modules.files import icons, images
from modules.files.models import ElementIcon, ImageLibraryItem, StoredFile
from modules.files.service import (
    INLINE_TYPES,
    MAX_FILE_BYTES,
    READERS,
    can_read,
    content,
    file_id,
    get,
    is_binary,
    ref,
    safe_name,
    save,
)

__all__ = [
    "INLINE_TYPES",
    "MAX_FILE_BYTES",
    "READERS",
    "ElementIcon",
    "ImageLibraryItem",
    "StoredFile",
    "can_read",
    "content",
    "file_id",
    "get",
    "icons",
    "images",
    "is_binary",
    "ref",
    "safe_name",
    "save",
]

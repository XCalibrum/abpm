# SPDX-License-Identifier: LicenseRef-ABPM
"""A25 — magazyn plików (bajty z typem zawartości). Publiczne API modułu."""

from modules.files import icons
from modules.files.models import ElementIcon, StoredFile
from modules.files.service import (
    INLINE_TYPES,
    MAX_FILE_BYTES,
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
    "ElementIcon",
    "StoredFile",
    "content",
    "file_id",
    "get",
    "icons",
    "is_binary",
    "ref",
    "safe_name",
    "save",
]

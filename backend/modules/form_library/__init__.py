# SPDX-License-Identifier: LicenseRef-ABPM
"""A24 — biblioteka formularzy (szablon = formularz z danymi). Publiczne API modułu."""

from modules.form_library.models import FormTemplate
from modules.form_library.service import (
    STORABLE,
    TemplateSpec,
    create,
    delete,
    get,
    search,
    to_dict,
    update,
)

__all__ = [
    "STORABLE",
    "FormTemplate",
    "TemplateSpec",
    "create",
    "delete",
    "get",
    "search",
    "to_dict",
    "update",
]

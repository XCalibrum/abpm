# SPDX-License-Identifier: LicenseRef-ABPM
"""A28 — poczta wychodząca (SMTP). Publiczne API modułu."""

from modules.mail.models import MailSettings
from modules.mail.service import (
    SECURITY,
    MailAuth,
    MailAuthPort,
    MailConfig,
    get_row,
    load,
    normalize_address,
    save,
    send,
    to_dict,
)

__all__ = [
    "SECURITY",
    "MailAuth",
    "MailAuthPort",
    "MailConfig",
    "MailSettings",
    "get_row",
    "load",
    "normalize_address",
    "save",
    "send",
    "to_dict",
]

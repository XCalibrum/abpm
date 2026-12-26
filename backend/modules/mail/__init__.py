# SPDX-License-Identifier: LicenseRef-ABPM
"""A28 — poczta wychodząca (SMTP). Publiczne API modułu."""

from modules.mail.models import MailSettings
from modules.mail.service import (
    SECURITY,
    MailAuth,
    MailAuthPort,
    MailConfig,
    check_message,
    get_row,
    load,
    maybe_sent,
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
    "check_message",
    "get_row",
    "load",
    "maybe_sent",
    "normalize_address",
    "save",
    "send",
    "to_dict",
]

# SPDX-License-Identifier: LicenseRef-ABPM
"""A28 — poczta wychodząca (SMTP). Publiczne API modułu."""

from modules.mail.design import (
    DEFAULT_COLOR,
    Design,
    load_design,
    merge,
    save_design,
)
from modules.mail.models import MailSettings
from modules.mail.render import (
    IMAGE_TYPES,
    MAX_IMAGE_BYTES,
    Composed,
    Picture,
    Rich,
    compose,
    sample_values,
    wrap,
)
from modules.mail.service import (
    SECURITY,
    MailAuth,
    MailAuthPort,
    MailConfig,
    check_message,
    deliver,
    get_row,
    load,
    maybe_sent,
    normalize_address,
    resolve_host,
    save,
    send,
    to_dict,
)
from modules.mail.templates import TEMPLATES, VARIABLES

__all__ = [
    "DEFAULT_COLOR",
    "IMAGE_TYPES",
    "MAX_IMAGE_BYTES",
    "SECURITY",
    "TEMPLATES",
    "VARIABLES",
    "Composed",
    "Design",
    "MailAuth",
    "MailAuthPort",
    "MailConfig",
    "MailSettings",
    "Picture",
    "Rich",
    "check_message",
    "compose",
    "deliver",
    "get_row",
    "load",
    "load_design",
    "maybe_sent",
    "merge",
    "normalize_address",
    "resolve_host",
    "sample_values",
    "save",
    "save_design",
    "send",
    "to_dict",
    "wrap",
]

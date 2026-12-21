# SPDX-License-Identifier: LicenseRef-ABPM
"""A11 — rozmowy z agentem (sesja CLI, załączniki). Publiczne API modułu."""

from modules.chat.models import Attachment, Conversation
from modules.chat.service import (
    compose_prompt,
    create_for_page,
    detail,
    get,
    get_own,
    list_for_agent,
    list_for_page,
    messages,
    purge_loop,
    purge_old,
    safe_name,
    send,
    to_dict_conv,
)

__all__ = [
    "Attachment",
    "Conversation",
    "compose_prompt",
    "create_for_page",
    "detail",
    "get",
    "get_own",
    "list_for_agent",
    "list_for_page",
    "messages",
    "purge_loop",
    "purge_old",
    "safe_name",
    "send",
    "to_dict_conv",
]

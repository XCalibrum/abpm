# SPDX-License-Identifier: LicenseRef-ABPM
"""A11 — rozmowy z agentem (sesja CLI, załączniki). Publiczne API modułu."""

from modules.chat.models import Attachment, Conversation
from modules.chat.service import (
    compose_prompt,
    detail,
    get,
    list_for_agent,
    messages,
    purge_loop,
    purge_old,
    safe_name,
)

__all__ = [
    "Attachment",
    "Conversation",
    "compose_prompt",
    "detail",
    "get",
    "list_for_agent",
    "messages",
    "purge_loop",
    "purge_old",
    "safe_name",
]

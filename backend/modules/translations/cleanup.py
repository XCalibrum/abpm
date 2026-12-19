# SPDX-License-Identifier: LicenseRef-ABPM
"""Usunięcie elementu zabiera jego wartości pól w innych językach (bez importów cudzych modułów)."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import delete, event, or_
from sqlalchemy.orm import Session

from modules.translations.models import FieldTranslation

#: tabela elementu → rodzaj w odnośniku pola (`agent:<id>:name`)
KINDS = {
    "agents": "agent",
    "library_skills": "skill",
    "processes": "process",
    "trigger_services": "trigger",
    "services": "service",
    "object_defs": "object",
    "object_list_views": "objview",
    "object_related_lists": "objrel",
    "pages": "page",
    "guides": "guide",
}


@event.listens_for(Session, "before_flush")
def _purge_field_translations(session: Session, _ctx: Any, _instances: Any) -> None:
    refs: list[str] = []
    for obj in session.deleted:
        kind = KINDS.get(getattr(obj, "__tablename__", ""))
        if kind:
            refs.append(f"{kind}:{cast(Any, obj).id}:")
    if refs:
        session.execute(
            delete(FieldTranslation).where(or_(*(FieldTranslation.ref.startswith(r) for r in refs)))
        )

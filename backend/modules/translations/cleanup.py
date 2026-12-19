# SPDX-License-Identifier: LicenseRef-ABPM
"""Usunięcie elementu zabiera jego wartości pól w innych językach (bez importów cudzych modułów)."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import column, delete, event, or_, select, table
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
    "object_quick_actions": "objaction",
    "pages": "page",
    "guides": "guide",
}

#: elementy obiektu, które baza usuwa kaskadą razem z nim (nie trafiają do `session.deleted`):
#: tabela, rodzaj w odnośniku i kolumny wskazujące obiekt
OBJECT_CHILDREN = (
    ("object_list_views", "objview", ("object_id",)),
    ("object_related_lists", "objrel", ("object_id", "child_object_id")),
    ("object_quick_actions", "objaction", ("object_id",)),
)


def _object_children(session: Session, object_ids: list[str]) -> list[str]:
    refs: list[str] = []
    for name, kind, cols in OBJECT_CHILDREN:
        t = table(name, column("id"), *(column(c) for c in cols))
        cond = or_(*(t.c[c].in_(object_ids) for c in cols))
        refs += [f"{kind}:{i}:" for i in session.execute(select(t.c.id).where(cond)).scalars()]
    return refs


@event.listens_for(Session, "before_flush")
def _purge_field_translations(session: Session, _ctx: Any, _instances: Any) -> None:
    refs: list[str] = []
    objects: list[str] = []
    for obj in session.deleted:
        name = getattr(obj, "__tablename__", "")
        kind = KINDS.get(name)
        if kind:
            refs.append(f"{kind}:{cast(Any, obj).id}:")
        if name == "object_defs":
            objects.append(cast(Any, obj).id)
    if objects:
        refs += _object_children(session, objects)
    if refs:
        session.execute(
            delete(FieldTranslation).where(or_(*(FieldTranslation.ref.startswith(r) for r in refs)))
        )

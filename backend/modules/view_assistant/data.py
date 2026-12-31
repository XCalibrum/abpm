# SPDX-License-Identifier: LicenseRef-ABPM
"""Rekordy i widoki list widziane i zmieniane przez agenta, z danymi do cofnięcia.

Zapis idzie zwykłą ścieżką serwera (``objects.records``), prawa człowieka sprawdza wywołujący w chwili zapisu.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.db import begin_write
from app.core.errors import Conflict, DomainError, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from modules import audit, objects
from modules.identity import Permission, Principal
from modules.view_assistant.models import ViewAction

VERSION_CONFLICT = "Rekord zmienił się od czasu, gdy go czytałeś. Przeczytaj go jeszcze raz (view_query) i spróbuj ponownie."


def fields_of(obj: objects.ObjectDef) -> list[dict[str, Any]]:
    return [f for f in obj.fields if not f.get("hidden")]


def secret_keys(obj: objects.ObjectDef) -> set[str]:
    return objects.records.confidential_keys(obj)


def shown(obj: objects.ObjectDef, data: dict[str, Any]) -> dict[str, Any]:
    """Wartości rekordu dla agenta: klucze pól, bez ukrytych, poufne zamaskowane."""
    secret = secret_keys(obj)
    return {
        f["key"]: objects.records.CONFIDENTIAL_MASK if f["key"] in secret else data[f["key"]]
        for f in fields_of(obj)
        if data.get(f["key"]) not in (None, "", [], {})
    }


def title_of(obj: objects.ObjectDef, rec: objects.ObjectRecord) -> str:
    key = objects.records.title_key(obj)
    value = rec.data.get(key) if key and key not in secret_keys(obj) else None
    return " ".join(str(value or rec.id).split())[:120]


def check_filter(obj: objects.ObjectDef, raw: Any) -> FilterGroup:
    """Filtr od agenta: znane pola i bez poufnych (inaczej dałoby się je odgadywać warunkami)."""
    try:
        tree = filter_expr.parse(raw or None) or FilterGroup()
    except (ValueError, TypeError) as exc:
        raise DomainError("view_assistant.bad_filter", "Filtr ma niepoprawny format.") from exc
    for c in filter_expr.conditions(tree):
        check_field(obj, c.field)
    return tree


def check_field(obj: objects.ObjectDef, key: str, *, extra: tuple[str, ...] = ()) -> None:
    if key in extra:
        return
    if key not in {f["key"] for f in fields_of(obj)}:
        raise DomainError("view_assistant.unknown_field", f"Obiekt nie ma pola „{key}”.")
    if key in secret_keys(obj):
        raise DomainError(
            "view_assistant.confidential",
            f"Pole „{key}” jest poufne: agent go nie filtruje ani nie zmienia.",
        )


async def list_tree(
    s: AsyncSession, obj: objects.ObjectDef, state: dict[str, Any]
) -> FilterGroup | None:
    """Filtr bieżącej listy: widok, filtry człowieka i szukanie (w pierwszym polu, jak na ekranie)."""
    items: list[Any] = []
    extra = check_filter(obj, state.get("filters"))
    if extra.items:
        items.append(extra)
    search = str(state.get("search") or "")
    fields = fields_of(obj)
    if search and fields and fields[0]["key"] not in secret_keys(obj):
        items.append(Condition(field=fields[0]["key"], op="contains", value=search))
    tree: FilterGroup | None = FilterGroup.model_construct(op="and", items=items) if items else None
    if view_id := str(state.get("view") or ""):
        tree = objects.views.combine(await objects.views.get_view(s, obj.id, view_id), tree)
    return tree


async def query(
    s: AsyncSession,
    obj: objects.ObjectDef,
    state: dict[str, Any],
    *,
    limit: int,
    offset: int,
) -> tuple[list[objects.ObjectRecord], int]:
    sort = str(state.get("sort") or "") or None
    if sort:
        check_field(obj, sort, extra=("created_at", "updated_at"))
    return await objects.records.query_records(
        s,
        obj,
        filters=await list_tree(s, obj, state),
        sort=sort,
        desc=bool(state.get("desc")),
        limit=limit,
        offset=offset,
    )


async def _resolve_reference(
    s: AsyncSession, actor: Principal, field: dict[str, Any], value: Any
) -> Any:
    """Odwołanie można podać jako id albo jako nazwę rekordu, gdy wskazuje ją dokładnie jeden."""
    if not isinstance(value, str) or not value:
        return value
    await objects.access.load(s, actor, str(field.get("ref_object")))
    target = await objects.get_live(s, str(field.get("ref_object")))
    found = await s.get(objects.ObjectRecord, value) if len(value) <= 36 else None
    if found is not None and found.object_id == target.id and found.deleted_at is None:
        return value
    key = objects.records.title_key(target)
    rows: list[objects.ObjectRecord] = []
    if key and key not in secret_keys(target):
        rows, _ = await objects.records.query_records(
            s,
            target,
            filters=FilterGroup(items=[Condition(field=key, op="eq", value=value)]),
            limit=2,
        )
    if len(rows) != 1:
        raise DomainError(
            "view_assistant.reference",
            f"{field['label']}: nie ma jednego rekordu „{value}” w obiekcie „{target.name}”. Podaj jego id.",
        )
    return rows[0].id


async def clean_values(
    s: AsyncSession, obj: objects.ObjectDef, actor: Principal, values: dict[str, Any]
) -> dict[str, Any]:
    by_key = {f["key"]: f for f in fields_of(obj)}
    out: dict[str, Any] = {}
    for key, value in values.items():
        check_field(obj, key)
        if by_key[key]["type"] == "file":
            raise DomainError("view_assistant.file", "Plik dodaje człowiek w formularzu.")
        if by_key[key]["type"] == "reference":
            value = await _resolve_reference(s, actor, by_key[key], value)
        out[key] = value
    return out


def _explain(exc: ValidationFailed) -> DomainError:
    text = " ".join(i.message for i in exc.issues) or exc.message
    return DomainError("view_assistant.invalid", text, status_code=422)


def _check_version(rec: objects.ObjectRecord, version: Any) -> None:
    if not version or str(version) != rec.updated_at.isoformat():
        raise Conflict("view_assistant.version", VERSION_CONFLICT)


def change(
    s: AsyncSession,
    *,
    message_id: str,
    conversation_id: str,
    actor_id: str,
    tab: str,
    run_id: str,
    op: str,
    payload: dict[str, Any],
) -> ViewAction:
    """Zapisana zmiana na liście w panelu i w audycie (człowiek oraz przebieg agenta)."""
    row = ViewAction(
        message_id=message_id,
        conversation_id=conversation_id,
        user_id=actor_id,
        tab=tab,
        type="change",
        op=op,
        status="applied",
        payload=payload,
    )
    s.add(row)
    audit.record(
        s,
        action=f"view_assistant.{op}",
        actor_type=audit.ActorType.AGENT,
        actor_id=actor_id,
        run_id=run_id,
        target_type="object_record" if "record_id" in payload else "object",
        target_id=str(payload.get("record_id") or payload["object_id"]),
        data={"object_id": payload["object_id"]},
    )
    return row


async def save_record(
    s: AsyncSession,
    obj: objects.ObjectDef,
    actor: Principal,
    *,
    record_id: str,
    version: Any,
    values: dict[str, Any],
) -> tuple[str, objects.ObjectRecord, dict[str, Any]]:
    """Nowy rekord (bez ``record_id``) albo zmiana. Zwraca działanie, rekord i dane do cofnięcia."""
    values = await clean_values(s, obj, actor, values)
    try:
        if not record_id:
            data = {k: v for k, v in values.items() if v not in (None, "")}
            rec = await objects.records.create_record(s, obj, data, created_by=actor.user_id)
            return "create", rec, {"version_before": None}
        rec = await objects.records.get_record(s, obj, record_id)
        _check_version(rec, version)
        before = {k: rec.data.get(k) for k in values}
        version_before = rec.updated_at.isoformat()
        rec = await objects.records.update_record(s, obj, record_id, values, actor_id=actor.user_id)
    except ValidationFailed as exc:
        raise _explain(exc) from exc
    return (
        "update",
        rec,
        {
            "before": objects.records.seal_values(obj, before, rec.id),
            "version_before": version_before,
        },
    )


async def delete_record(
    s: AsyncSession, obj: objects.ObjectDef, actor: Principal, *, record_id: str, version: Any
) -> tuple[objects.ObjectRecord, dict[str, Any]]:
    rec = await objects.records.get_record(s, obj, record_id)
    _check_version(rec, version)
    version_before = rec.updated_at.isoformat()
    await objects.records.delete_record(s, obj, record_id, actor_id=actor.user_id)
    await s.refresh(rec, ["updated_at"])
    return rec, {"version_before": version_before}


def _flat(tree: FilterGroup) -> list[Any]:
    """Warunki grupy I bez zbędnych zagnieżdżeń (widok ma się dać czytać w edytorze filtrów)."""
    if tree.op != "and":
        return [tree] if tree.items else []
    return [x for i in tree.items for x in (_flat(i) if isinstance(i, FilterGroup) else [i])]


async def save_view(
    s: AsyncSession,
    obj: objects.ObjectDef,
    actor: Principal,
    state: dict[str, Any],
    spec: dict[str, Any],
) -> tuple[str, objects.ObjectListView, dict[str, Any]]:
    """Widok listy z bieżących filtrów i kolumn (albo podanych). ``id`` = zmiana istniejącego."""
    actor.require(Permission.OBJECT_MANAGE)
    view_id = str(spec.get("id") or "") or None
    old = await objects.views.get_view(s, obj.id, view_id) if view_id else None
    before = objects.views.to_dict(old) if old else None
    columns = spec.get("columns") or state.get("columns") or (old.columns if old else None)
    tree: FilterGroup | None
    if "filters" in spec:
        tree = check_filter(obj, spec.get("filters"))
    else:
        tree = await list_tree(s, obj, {**state, "view": state.get("view") or view_id or ""})
    try:
        body = objects.ListViewSpec(
            name=str(spec.get("name") or (old.name if old else "")),
            columns=list(columns or [f["key"] for f in fields_of(obj)]),
            filters=FilterGroup.model_validate(
                FilterGroup.model_construct(
                    op="and", items=_flat(tree or FilterGroup())
                ).model_dump()
            ),
            run_action=old.run_action if old else True,
        )
        view = await objects.views.save_view(s, actor, obj, body, view_id)
    except ValidationFailed as exc:
        raise _explain(exc) from exc
    except ValueError as exc:
        raise DomainError(
            "view_assistant.bad_view", "Podaj nazwę widoku i poprawne filtry."
        ) from exc
    return (
        ("view_update" if old else "view_create"),
        view,
        {
            "before": before,
            "after": objects.views.to_dict(view),
        },
    )


def change_view(row: ViewAction) -> dict[str, Any]:
    p = row.payload
    return {
        "id": row.id,
        "op": row.op,
        "status": row.status,
        "object": p.get("object", ""),
        "object_id": p.get("object_id", ""),
        "record_id": p.get("record_id"),
        "title": p.get("title", ""),
        "fields": p.get("fields", []),
        "message": (row.result or {}).get("message", ""),
    }


async def _undo_record(s: AsyncSession, actor: Principal, row: ViewAction) -> str | None:
    """Cofa zmianę rekordu i zwraca nową wersję. Rekord zmieniony później = konflikt."""
    p = row.payload
    actor.require(Permission.RECORD_MANAGE)
    await objects.access.load(s, actor, p["object_id"])
    obj = await objects.get_live(s, p["object_id"])
    record_id = p["record_id"]
    rec = await s.get(objects.ObjectRecord, record_id, populate_existing=True)
    if rec is None or rec.updated_at.isoformat() != p["version_after"]:
        raise Conflict("view_assistant.changed_later", "Ktoś zmienił ten rekord później.")
    if row.op == "create":
        await objects.records.delete_record(s, obj, record_id, actor_id=actor.user_id)
    elif row.op == "update":
        before = objects.records.open_values(obj.id, p["before"], record_id)
        await objects.records.update_record(s, obj, record_id, before, actor_id=actor.user_id)
    else:
        await objects.records.restore_record(s, obj, record_id, actor_id=actor.user_id)
    await s.flush()
    await s.refresh(rec, ["updated_at"])
    return rec.updated_at.isoformat()


async def _undo_view(s: AsyncSession, actor: Principal, row: ViewAction) -> None:
    actor.require(Permission.OBJECT_MANAGE)
    p = row.payload
    await objects.access.load(s, actor, p["object_id"])
    obj = await objects.get_live(s, p["object_id"])
    after = p["after"]
    current = await objects.views.get_view(s, obj.id, after["id"])
    if objects.views.to_dict(current) != after:
        raise Conflict("view_assistant.changed_later", "Ktoś zmienił ten widok później.")
    if row.op == "view_create":
        await objects.views.delete_view(s, actor, obj.id, after["id"])
        return
    before = p["before"]
    spec = objects.ListViewSpec(
        name=before["name"],
        columns=before["columns"],
        filters=before["filters"],
        run_action=before["run_action"],
    )
    await objects.views.save_view(s, actor, obj, spec, after["id"])


async def undo(s: AsyncSession, actor: Principal, row: ViewAction) -> None:
    """Cofnięcie z panelu. Brak prawa to odmowa. Gdy przywrócić się nie da, działanie dostaje status
    ``conflict`` z powodem, a nic się nie zmienia."""
    if row.status != "applied":
        raise Conflict("view_assistant.not_applied", "Tej zmiany nie da się już cofnąć.")
    await begin_write(s)
    try:
        async with s.begin_nested():
            if row.op.startswith("view_"):
                await _undo_view(s, actor, row)
            else:
                version = await _undo_record(s, actor, row)
                await _move_versions(s, row, version)
    except DomainError as exc:
        if exc.status_code == 403:
            raise
        row.status = "conflict"
        row.result = {"message": exc.message}
        return
    row.status = "undone"
    audit.record(
        s,
        action="view_assistant.undo",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object_record" if row.payload.get("record_id") else "object",
        target_id=str(row.payload.get("record_id") or row.payload["object_id"]),
        data={"object_id": row.payload["object_id"], "op": row.op},
    )


async def _move_versions(s: AsyncSession, row: ViewAction, version: str | None) -> None:
    """Po cofnięciu rekord ma nową wersję. Wcześniejsza zmiana agenta tego rekordu nadal ma się dać cofnąć."""
    previous = row.payload.get("version_before")
    if not previous:
        return
    others = await s.scalars(
        select(ViewAction).where(
            ViewAction.conversation_id == row.conversation_id,
            ViewAction.type == "change",
            ViewAction.status == "applied",
            ViewAction.id != row.id,
        )
    )
    for other in others:
        p = other.payload
        if p.get("record_id") == row.payload["record_id"] and p.get("version_after") == previous:
            other.payload = {**p, "version_after": version}

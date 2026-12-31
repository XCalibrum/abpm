# SPDX-License-Identifier: LicenseRef-ABPM
"""Szybkie akcje: zapis z walidacją wobec procesu i obiektu, lista widocznych na rekordzie, dane wejściowe z rekordu.

Akcja działa tylko na opublikowanej wersji procesu (ta sama zasada co każdy start). Zmiana procesu albo obiektu po
zapisie akcji nie psuje zapisu: akcja dostaje uwagi (``problems``) i znika z menu rekordu, dopóki ktoś jej nie poprawi.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from modules import audit, forms, objects, processes
from modules.identity import Principal
from modules.quick_actions.models import QuickAction
from modules.quick_actions.spec import MAX_ACTIONS, Param, QuickActionSpec

#: rodzaje startu, które da się wywołać z rekordu (jak „Uruchom proces” przy rekordzie)
STARTABLE = ("manual", "form", "event", "object")
#: typy pól rekordu, których wartość wpisuje się w parametr tekstowy jako tekst
TEXT_INPUTS = ("text", "textarea")


def object_fields(obj: objects.ObjectDef) -> list[dict[str, Any]]:
    """Widoczne pola opublikowanej wersji obiektu (nieopublikowany obiekt nie ma żadnych)."""
    return [f for f in obj.published_fields or [] if not f.get("hidden")]


async def process_info(s: AsyncSession, actor: Principal, process_id: str) -> dict[str, Any] | None:
    """Proces widziany przez osobę: nazwa, czy opublikowany, parametry wejściowe opublikowanej wersji.
    ``None``: procesu nie ma albo osoba go nie widzi."""
    try:
        process = await processes.get_for(s, actor, process_id)
    except NotFound:
        return None
    try:
        spec = await processes.published_spec(s, process)
    except DomainError:
        return {"id": process.id, "name": process.name, "published": False, "inputs": []}
    found = await processes.issues(s, spec, process.id)
    return {
        "id": process.id,
        "name": spec.name,
        "published": True,
        "trigger": spec.trigger.kind,
        "ready": not found,
        "inputs": [
            {
                "key": f.key,
                "label": f.label,
                "type": f.type,
                "required": f.required and f.type != "boolean",
                "object_id": f.object_id or "",
                "field": f.model_dump(),
            }
            for f in spec.inputs.input_fields()
        ],
    }


def _constant_issue(field: dict[str, Any], value: Any, path: str) -> Issue | None:
    """Stała sprawdzona tak, jak sprawdzi ją start procesu (typ, zakres, opcje)."""
    form = forms.Form.model_validate({"sections": [{"fields": [{**field, "required": False}]}]})
    _, bad = forms.validate_values(form, {field["key"]: value})
    if not bad:
        return None
    return Issue(
        "quick_actions.bad_value", f"{field['label'] or field['key']}: {bad[0].message}", path
    )


def problems(
    obj: objects.ObjectDef, spec: QuickActionSpec, info: dict[str, Any] | None
) -> list[Issue]:
    """Co nie pozwala uruchomić akcji (pusta lista: akcja gotowa)."""
    return check(obj, spec.params, spec.visibility, info, "Reguła widoczności", "visibility")


def check(
    obj: objects.ObjectDef,
    params: list[Param],
    rule: filter_expr.FilterGroup,
    info: dict[str, Any] | None,
    rule_name: str,
    rule_path: str,
) -> list[Issue]:
    """Proces i dane wejściowe z rekordu (wspólne dla szybkiej akcji i wyzwalacza rekordu)."""
    if info is None:
        return [
            Issue(
                "quick_actions.process_missing",
                "Proces nie istnieje albo nie masz do niego dostępu. Wybierz inny proces.",
                "process_id",
            )
        ]
    if not info["published"]:
        return [
            Issue(
                "quick_actions.not_published",
                f"Proces „{info['name']}” nie jest opublikowany. Opublikuj go w edytorze procesu.",
                "process_id",
            )
        ]
    out: list[Issue] = []
    if info["trigger"] not in STARTABLE:
        out.append(
            Issue(
                "quick_actions.not_startable",
                f"Proces „{info['name']}” uruchamia tylko inny proces. Wybierz proces startowany przez człowieka.",
                "process_id",
            )
        )
    if not info["ready"]:
        out.append(
            Issue(
                "quick_actions.not_ready",
                f"Proces „{info['name']}” ma uwagi do poprawy. Popraw je w edytorze procesu.",
                "process_id",
            )
        )
    inputs = {i["key"]: i for i in info["inputs"]}
    fields = {f["key"]: f for f in object_fields(obj)}
    seen: set[str] = set()
    for n, p in enumerate(params):
        path = f"params.{n}"
        target = inputs.get(p.key)
        if target is None:
            out.append(
                Issue("quick_actions.unknown_param", f"Proces nie ma parametru „{p.key}”.", path)
            )
            continue
        if p.key in seen:
            out.append(
                Issue(
                    "quick_actions.duplicate_param",
                    f"Parametr „{target['label']}” jest podany dwa razy.",
                    path,
                )
            )
        seen.add(p.key)
        name = target["label"] or p.key
        if target["type"] == "table":
            out.append(
                Issue(
                    "quick_actions.table_param",
                    f"Parametru „{name}” (tabela) nie da się wypełnić z rekordu.",
                    path,
                )
            )
        elif p.source == "record":
            if target["type"] != "record" or target["object_id"] != obj.id:
                out.append(
                    Issue(
                        "quick_actions.record_param",
                        f"„Ten rekord” pasuje tylko do parametru typu „Rekord” obiektu „{obj.name}”.",
                        path,
                    )
                )
        elif p.source == "field":
            source = fields.get(p.field)
            if source is None:
                out.append(
                    Issue(
                        "quick_actions.unknown_field",
                        f"{name}: obiekt nie ma pola „{p.field or '?'}”.",
                        path,
                    )
                )
            elif target["type"] == "record" and not (
                source["type"] == "reference" and source.get("ref_object") == target["object_id"]
            ):
                out.append(
                    Issue(
                        "quick_actions.record_field",
                        f"{name}: wybierz pole „Odwołanie” do obiektu tego parametru.",
                        path,
                    )
                )
        elif target["type"] == "record":
            out.append(
                Issue(
                    "quick_actions.record_value",
                    f"{name}: parametr typu „Rekord” wypełnij rekordem, a nie stałą.",
                    path,
                )
            )
        elif (bad := _constant_issue(target["field"], p.value, path)) is not None:
            out.append(bad)
    for key, target in inputs.items():
        if target["required"] and key not in seen:
            out.append(
                Issue(
                    "quick_actions.missing_param",
                    f"Uzupełnij parametr „{target['label'] or key}”: proces go wymaga.",
                    "params",
                )
            )
    for c in filter_expr.conditions(rule):
        if c.field not in fields:
            out.append(
                Issue(
                    "quick_actions.unknown_field",
                    f"{rule_name} używa nieznanego pola „{c.field or '?'}”.",
                    rule_path,
                )
            )
    return out


def to_spec(item: QuickAction) -> QuickActionSpec:
    return QuickActionSpec.model_validate(
        {
            "label": item.label,
            "description": item.description,
            "icon": item.icon,
            "process_id": item.process_id,
            "params": item.params,
            "visibility": item.visibility or {},
        }
    )


async def describe(
    s: AsyncSession, actor: Principal, obj: objects.ObjectDef, item: QuickAction
) -> dict[str, Any]:
    info = await process_info(s, actor, item.process_id)
    spec = to_spec(item)
    return {
        "id": item.id,
        "object_id": item.object_id,
        **spec.model_dump(),
        "process_name": info["name"] if info else "",
        "problems": [i.message for i in problems(obj, spec, info)],
    }


async def list_actions(s: AsyncSession, object_id: str) -> list[QuickAction]:
    rows = await s.scalars(select(QuickAction).where(QuickAction.object_id == object_id))
    return sorted(rows, key=lambda a: (a.position, a.created_at, a.id))


async def get_action(s: AsyncSession, object_id: str, action_id: str) -> QuickAction:
    item = await s.get(QuickAction, action_id)
    if item is None or item.object_id != object_id:
        raise NotFound("szybka akcja", action_id)
    return item


def _audit(s: AsyncSession, actor: Principal, action: str, item: QuickAction) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object",
        target_id=item.object_id,
        data={"quick_action_id": item.id, "label": item.label, "process_id": item.process_id},
    )


async def save(
    s: AsyncSession,
    actor: Principal,
    obj: objects.ObjectDef,
    spec: QuickActionSpec,
    action_id: str | None = None,
) -> QuickAction:
    """Nowa akcja albo zmiana istniejącej. Zapisuje się tylko akcja gotowa do uruchomienia."""
    objects.access.ensure_edit(actor, obj)
    item = await get_action(s, obj.id, action_id) if action_id else None
    others = [a for a in await list_actions(s, obj.id) if a.id != action_id]
    if any(a.label.lower() == spec.label.lower() for a in others):
        raise ValidationFailed(
            "Popraw szybką akcję.",
            [Issue("quick_actions.label_taken", "Akcja o tej etykiecie już istnieje.", "label")],
        )
    if item is None and len(others) >= MAX_ACTIONS:
        raise Conflict("quick_actions.limit", f"Najwyżej {MAX_ACTIONS} szybkich akcji w obiekcie.")
    found = problems(obj, spec, await process_info(s, actor, spec.process_id))
    if found:
        raise ValidationFailed("Popraw szybką akcję.", found)
    action = "object.quick_action_update" if item else "object.quick_action_create"
    if item is None:
        position = await s.scalar(
            select(func.coalesce(func.max(QuickAction.position), -1)).where(
                QuickAction.object_id == obj.id
            )
        )
        item = QuickAction(object_id=obj.id, position=int(position or 0) + 1)
        s.add(item)
    item.label, item.description, item.icon = spec.label, spec.description, spec.icon
    item.process_id = spec.process_id
    item.params = [p.model_dump() for p in spec.params]
    item.visibility = spec.visibility.model_dump()
    await s.flush()
    _audit(s, actor, action, item)
    return item


async def reorder(s: AsyncSession, actor: Principal, object_id: str, ids: list[str]) -> None:
    """Kolejność w menu rekordu. Akcje spoza listy idą na koniec w dotychczasowej kolejności."""
    objects.access.ensure_edit(actor, await objects.get(s, object_id))
    rows = await list_actions(s, object_id)
    rank = {i: n for n, i in enumerate(ids)}
    ordered = sorted(rows, key=lambda a: (rank.get(a.id, len(ids)), a.position))
    for n, a in enumerate(ordered):
        a.position = n
    await s.flush()


async def delete(s: AsyncSession, actor: Principal, object_id: str, action_id: str) -> None:
    objects.access.ensure_edit(actor, await objects.get(s, object_id))
    item = await get_action(s, object_id, action_id)
    _audit(s, actor, "object.quick_action_delete", item)
    await s.delete(item)
    await s.flush()


async def for_record(
    s: AsyncSession, actor: Principal, obj: objects.ObjectDef, data: dict[str, Any]
) -> list[dict[str, Any]]:
    """Akcje do pokazania w menu rekordu: reguła widoczności spełniona, proces widoczny i gotowy."""
    out: list[dict[str, Any]] = []
    for item in await list_actions(s, obj.id):
        spec = to_spec(item)
        if not objects.records.matches(spec.visibility, data):
            continue
        if problems(obj, spec, await process_info(s, actor, item.process_id)):
            continue
        out.append(
            {
                "id": item.id,
                "label": item.label,
                "description": item.description,
                "icon": item.icon,
            }
        )
    return out


def values_for(
    spec: QuickActionSpec, info: dict[str, Any], record_id: str, data: dict[str, Any]
) -> dict[str, Any]:
    """Dane wejściowe procesu: pola rekordu, stałe i sam rekord. Puste pole rekordu nie trafia do danych."""
    return param_values(spec.params, info, record_id, data)


def param_values(
    params: list[Param], info: dict[str, Any], record_id: str, data: dict[str, Any]
) -> dict[str, Any]:
    inputs = {i["key"]: i for i in info["inputs"]}
    out: dict[str, Any] = {}
    for p in params:
        if p.source == "record":
            value: Any = record_id
        elif p.source == "field":
            value = data.get(p.field)
        else:
            value = p.value
        if value is None or value == "" or value == []:
            continue
        if inputs[p.key]["type"] in TEXT_INPUTS and not isinstance(value, str):
            value = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
        out[p.key] = value
    return out


def uses_record(spec: QuickActionSpec) -> bool:
    return any(p.source == "record" for p in spec.params)

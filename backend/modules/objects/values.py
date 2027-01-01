# SPDX-License-Identifier: LicenseRef-ABPM
"""Reguły wartości przy zapisie rekordu: listy zależne, typy obiektu, przejścia i reguły walidacji.

Sprawdzane jest tylko to, co zapis zmienia: rekord sprzed reguły da się dalej edytować w innych polach.
Te same reguły dla list zależnych i przejść ma przeglądarka (``frontend/src/modules/objects/valueRules.ts``).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import locale
from app.core.errors import Issue, ValidationFailed
from modules import translations
from modules.objects import formula as formulas
from modules.objects.models import ObjectDef
from modules.objects.spec import RuleCondition, RuleGroup, ValidationRule, rule_problem


def _visible(obj: ObjectDef) -> list[dict[str, Any]]:
    return [f for f in obj.fields if not f.get("hidden")]


def with_defaults(obj: Any, data: dict[str, Any]) -> dict[str, Any]:
    """Nowy rekord bez typu dostaje domyślny."""
    for f in _visible(obj):
        if f.get("record_type") and f.get("default_type") and data.get(f["key"]) in (None, ""):
            return {**data, f["key"]: f["default_type"]}
    return data


def allowed(obj: ObjectDef, key: str, data: Mapping[str, Any]) -> set[str] | None:
    """Wartości dozwolone dla pola przy tych danych rekordu (``None`` = wszystkie opcje)."""
    fields = {f["key"]: f for f in _visible(obj)}
    field = fields.get(key)
    if field is None:
        return None
    out: set[str] | None = None
    ctrl = field.get("controlled_by") or ""
    if ctrl in fields and field.get("dependency"):
        source = data.get(ctrl)
        out = set(field["dependency"].get(source, [])) if isinstance(source, str) else set()
    for kind in fields.values():
        if not kind.get("record_type"):
            continue
        chosen = data.get(kind["key"])
        narrowed = (
            (kind.get("type_values") or {}).get(chosen, {}) if isinstance(chosen, str) else {}
        )
        if key in narrowed:
            out = set(narrowed[key]) if out is None else out & set(narrowed[key])
    return out


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def _labels(field: dict[str, Any], keys: list[str]) -> str:
    names = {o["key"]: o["label"] for o in field.get("options") or [] if isinstance(o, dict)}
    return ", ".join(f"„{names.get(k, k)}”" for k in keys)


def _choice_issues(
    obj: ObjectDef, data: dict[str, Any], before: dict[str, Any] | None
) -> list[Issue]:
    old = before or {}
    changed = {k for k in {*old, *data} if old.get(k) != data.get(k)}
    kinds = {f["key"] for f in _visible(obj) if f.get("record_type")}
    out: list[Issue] = []
    for f in _visible(obj):
        if f["type"] not in ("choice", "multi"):
            continue
        key, value = f["key"], data.get(f["key"])
        watched = {key, f.get("controlled_by") or "", *kinds}
        if not _empty(value) and (before is None or watched & changed):
            permitted = allowed(obj, key, data)
            picked = value if isinstance(value, list) else [value]
            bad = [str(v) for v in picked if permitted is not None and v not in permitted]
            if bad:
                out.append(
                    Issue(
                        "objects.value_not_allowed",
                        f"{f['label']}: {_labels(f, bad)} nie pasuje do pozostałych wartości rekordu.",
                        f"data.{key}",
                    )
                )
                continue
        if problem := _transition_problem(f, old.get(key), value, before is None):
            out.append(Issue("objects.bad_transition", problem, f"data.{key}"))
    return out


def _transition_problem(field: dict[str, Any], old: Any, new: Any, creating: bool) -> str | None:
    flow = field.get("transitions")
    if not flow or old == new or (creating and _empty(new)):
        return None
    if _empty(old):
        start = flow.get("start") or []
        if start and new not in start:
            return f"{field['label']}: na początek można wybrać tylko {_labels(field, start)}."
        return None
    targets = [e["target"] for e in flow.get("edges", []) if e["source"] == old]
    if new in targets:
        return None
    if not targets:
        return f"{field['label']}: wartości {_labels(field, [old])} nie można już zmienić."
    return f"{field['label']}: z {_labels(field, [old])} można przejść tylko na {_labels(field, targets)}."


def _holds(item: RuleCondition | RuleGroup, data: Mapping[str, Any]) -> bool:
    if isinstance(item, RuleGroup):
        test = all if item.op == "and" else any
        return test(_holds(i, data) for i in item.items)
    value = data.get(item.field)
    if item.op in ("empty", "filled"):
        return _empty(value) == (item.op == "empty")
    from modules.objects.records import _match  # lokalnie: records importuje ten moduł

    return _match(value, item)  # type: ignore[arg-type]


async def _rule_issues(
    s: AsyncSession, obj: ObjectDef, data: dict[str, Any], before: dict[str, Any] | None
) -> list[Issue]:
    fields = _visible(obj)
    keys = {f["key"] for f in fields}
    # pole tak/nie bez wartości to „nie”
    unset = {f["key"]: False for f in fields if f["type"] == "boolean"}
    empty = dict.fromkeys(keys)
    context = formulas.Context(
        {**empty, **unset, **data}, None if before is None else {**empty, **unset, **before}
    )
    hit: list[tuple[ValidationRule, str]] = []
    for raw in obj.rules or []:
        rule = ValidationRule.model_validate(raw)
        if not rule.active or rule_problem(rule, keys):
            continue  # reguła wskazująca usunięte pole nie działa
        try:
            if (
                _holds(rule.when, context.data)
                if rule.when
                else formulas.evaluate(formulas.parse(rule.formula), context)
            ):
                hit.append((rule, ""))
        except formulas.FormulaError:
            hit.append(
                (rule, f"Reguła „{rule.name}” ma błąd w formule. Popraw ją w ustawieniach obiektu.")
            )
    if not hit:
        return []
    refs = [f"object:{obj.id}:rule:{rule.key}" for rule, _ in hit]
    current = locale.current()
    texts = await translations.resolve_fields(s, refs, current) if current else {}
    return [
        Issue(
            "objects.rule",
            broken or texts.get(ref) or rule.message,
            f"data.{rule.field}" if rule.field else "data",
            {"rule": rule.key},
        )
        for ref, (rule, broken) in zip(refs, hit, strict=True)
    ]


async def check(
    s: AsyncSession, obj: ObjectDef, data: dict[str, Any], before: dict[str, Any] | None
) -> None:
    """``before``: dane sprzed zapisu (``None`` = nowy rekord). ``data``: rekord, który miałby powstać."""
    issues = _choice_issues(obj, data, before)
    issues += await _rule_issues(s, obj, data, before)
    if not issues:
        return
    # reguła użytkownika mówi sama za siebie, więc jej komunikat jest też nagłówkiem błędu
    rules = list(dict.fromkeys(i.message for i in issues if i.code == "objects.rule"))
    raise ValidationFailed(" ".join(rules) or "Popraw dane rekordu.", issues)

# SPDX-License-Identifier: LicenseRef-ABPM
"""A24 — biblioteka szablonów formularzy: CRUD, widoczność, dopasowanie do formularza zadania."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from app.core.revision import revision
from app.core.text import contains
from modules import audit, forms, identity
from modules.form_library.models import FormTemplate
from modules.identity import Principal, access

#: rodzaje pól, których wartość można zapisać w szablonie (reszta to dane konkretnej sprawy)
STORABLE = ("text", "textarea", "number", "date", "boolean", "choice", "multi")
#: układ bez wartości, który szablon też pamięta
LAYOUT = ("spacer", "info", "image")
KIND = "szablon formularza"


class TemplateSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    visibility: access.Visibility = "private"
    form: forms.Form
    values: dict[str, Any] = Field(default_factory=dict)


def plain_form(form: forms.Form) -> forms.Form:
    """Formularz bez wiązań z procesem: zostają pola wypełniane przez człowieka i układ."""
    sections = []
    for section in form.sections:
        fields = []
        for f in section.fields:
            if f.type not in STORABLE and not (f.type in LAYOUT and not f.ai):
                continue
            data = f.model_dump(exclude_defaults=True)
            for key in ("source", "step", "part", "ai", "ai_mode", "prompt", "field", "path"):
                data.pop(key, None)
            data.pop("operation", None)
            data.pop("editable", None)
            if f.type not in LAYOUT:
                data.pop("value", None)
            data.update(key=f.key, type=f.type, required=f.required)
            fields.append(data)
        if fields:
            sections.append({"title": section.title, "columns": section.columns, "fields": fields})
    out = forms.Form.model_validate({"sections": sections})
    if not any(f.type in STORABLE for f in out.all_fields()):
        message = "Dodaj co najmniej jedno pole: tekst, liczbę, datę, tak/nie albo wybór."
        raise ValidationFailed(message, [Issue("form_library.no_fields", message, "form")])
    return out


def clean_values(form: forms.Form, values: dict[str, Any]) -> dict[str, Any]:
    """Dane szablonu według pól formularza. Puste i obce klucze odpadają, pole wymagane może zostać puste."""
    given = {k: v for k, v in values.items() if v not in (None, "", [])}
    optional = form.model_copy(deep=True)
    for f in optional.all_fields():
        f.required = False
    clean, issues = forms.validate_values(optional, given)
    if issues:
        raise ValidationFailed("Popraw dane szablonu.", issues)
    return {k: v for k, v in clean.items() if k in given}


def parse_fits(raw: str) -> list[tuple[str, str]]:
    """``klucz:rodzaj,klucz:rodzaj`` → pary; śmieci odpadają."""
    pairs = (part.split(":", 1) for part in raw.split(",")[:100] if ":" in part)
    return [(key, kind) for key, kind in pairs]


def matches(item: FormTemplate, fits: list[tuple[str, str]]) -> int:
    """Ile pól wskazanego formularza szablon potrafi wypełnić (ten sam klucz i rodzaj, niepusta wartość)."""
    own = {f["key"]: f["type"] for s in item.form["sections"] for f in s["fields"]}
    return sum(1 for key, kind in fits if own.get(key) == kind and key in item.values)


def _labels(item: FormTemplate) -> list[str]:
    return [f["label"] for s in item.form["sections"] for f in s["fields"] if f["type"] in STORABLE]


def content(item: FormTemplate) -> dict[str, Any]:
    """Treść podmieniana przez zapis szablonu."""
    return {
        "name": item.name,
        "description": item.description,
        "visibility": item.visibility,
        "form": item.form,
        "values": item.values,
    }


def to_dict(item: FormTemplate, me: Principal) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "visibility": item.visibility,
        "folder_id": item.folder_id,
        "owner_id": item.owner_id,
        "form": item.form,
        "values": item.values,
        "can_edit": access.can_edit(me, item.owner_id),
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
        "revision": revision(content(item)),
    }


def summary(item: FormTemplate, me: Principal) -> dict[str, Any]:
    d = to_dict(item, me)
    del d["form"], d["values"]
    return {**d, "field_count": len(_labels(item)), "filled": len(item.values)}


async def get(s: AsyncSession, me: Principal, template_id: str) -> FormTemplate:
    item = await s.get(FormTemplate, template_id)
    if item is None:
        raise NotFound(KIND, template_id)
    access.ensure_view(me, item, KIND)
    return item


async def search(
    s: AsyncSession,
    me: Principal,
    *,
    q: str = "",
    scope: str = "all",
    folder_id: str | None = None,
    fits: list[tuple[str, str]] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Szablony widoczne dla użytkownika. Z ``fits`` tylko te, które coś wypełnią, najlepsze najpierw."""
    stmt = identity.library.apply_filters(
        select(FormTemplate).order_by(func.lower(FormTemplate.name)),
        FormTemplate,
        me,
        scope=scope,
        folder_id=folder_id,
    )
    rows = list(await s.scalars(stmt))
    if q:
        rows = [r for r in rows if contains(r.name, q)]
    scored = [(matches(r, fits) if fits is not None else 0, r) for r in rows]
    if fits is not None:
        scored = sorted((x for x in scored if x[0]), key=lambda x: -x[0])
    page = [
        {**summary(r, me), **({"matches": n} if fits is not None else {})}
        for n, r in scored[offset : offset + limit]
    ]
    return page, len(scored)


async def _check_name(s: AsyncSession, owner_id: str, name: str, own_id: str | None) -> None:
    stmt = select(FormTemplate.id).where(
        FormTemplate.owner_id == owner_id, FormTemplate.name == name
    )
    found = await s.scalar(stmt)
    if found and found != own_id:
        message = "Masz już szablon o tej nazwie. Wybierz inną."
        raise ValidationFailed(message, [Issue("form_library.name_taken", message, "name")])


def _audit(s: AsyncSession, me: Principal, action: str, item: FormTemplate) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=me.user_id,
        target_type="form_template",
        target_id=item.id,
        data={"name": item.name, "visibility": item.visibility},
    )


def _apply(item: FormTemplate, spec: TemplateSpec) -> None:
    form = plain_form(spec.form)
    item.name, item.description, item.visibility = spec.name, spec.description, spec.visibility
    # pełny zapis: kreator w UI oczekuje każdego pola (np. pustej listy opcji)
    item.form = form.model_dump(mode="json")
    item.values = clean_values(form, spec.values)


async def create(s: AsyncSession, me: Principal, spec: TemplateSpec) -> FormTemplate:
    await _check_name(s, me.user_id, spec.name, None)
    item = FormTemplate(owner_id=me.user_id)
    _apply(item, spec)
    s.add(item)
    await s.flush()
    _audit(s, me, "form_template.create", item)
    return item


async def update(
    s: AsyncSession, me: Principal, template_id: str, spec: TemplateSpec
) -> FormTemplate:
    item = await get(s, me, template_id)
    access.ensure_edit(me, item, KIND)
    await _check_name(s, item.owner_id, spec.name, item.id)
    _apply(item, spec)
    await s.flush()
    _audit(s, me, "form_template.update", item)
    return item


async def delete(s: AsyncSession, me: Principal, template_id: str) -> None:
    item = await get(s, me, template_id)
    access.ensure_edit(me, item, KIND)
    _audit(s, me, "form_template.delete", item)
    await s.delete(item)
    await s.flush()

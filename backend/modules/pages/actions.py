# SPDX-License-Identifier: LicenseRef-ABPM
"""Przycisk „Uruchom proces” na stronie.

Proces i mapowanie parametrów pochodzą wyłącznie z opublikowanej wersji strony, a nie od przeglądarki. Udostępnienie
strony daje prawo uruchomienia tego procesu (jak rozmowy z agentem na stronie), przebieg należy do klikającego,
a strona zapisuje to w audycie.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import listing
from app.core.errors import DomainError, Issue, NotFound, ValidationFailed
from modules import audit, engine, forms, objects, processes
from modules.identity import Permission, Principal
from modules.pages.data import Params, _filters
from modules.pages.models import Page
from modules.pages.spec import Component, PageSpec


def component(spec: PageSpec, component_id: str) -> Component:
    c = next((x for x in spec.components if x.id == component_id), None)
    if c is None or c.type != "button" or c.action != "process":
        raise NotFound("komponent", component_id)
    return c


async def _process(s: AsyncSession, c: Component) -> tuple[Any, Any]:
    try:
        process = await processes.get(s, c.process_id)
    except NotFound:
        raise DomainError(
            "pages.process_missing",
            "Proces tego przycisku został usunięty. Zmień konfigurację strony.",
        ) from None
    return process, await processes.published_spec(s, process)


def _constants(spec: Any) -> set[str]:
    """Parametry, które mają stałą wartość w bloczku startowym procesu (oglądający ich nie podaje)."""
    if spec.trigger.kind == "event":
        return set()
    return {
        k
        for k, v in (spec.trigger.params or {}).items()
        if not (isinstance(v, dict) and "event" in v)
    }


def _split(spec: Any, c: Component, params: Params) -> tuple[dict[str, str], set[str]]:
    """``(wartości z parametrów strony, klucze do wpisania przez oglądającego)``. Mapowanie bez wartości (strona
    otwarta bez rekordu) zostaje do wpisania."""
    known = {f.key for f in spec.inputs.input_fields()}
    mapped = {
        i.key: chosen[0]
        for i in c.process_inputs
        if i.key in known and (chosen := listing.picked(params.get(i.param)))
    }
    return mapped, known - set(mapped) - _constants(spec)


def _asked_form(spec: Any, asked: set[str]) -> forms.Form | None:
    """Formularz startu bez pól, które mają już wartość. ``None`` = nie ma o co pytać."""
    if not asked:
        return None
    sections = [
        sec.model_copy(
            update={"fields": [f for f in sec.fields if not f.is_input or f.key in asked]}
        )
        for sec in spec.inputs.sections
    ]
    form: forms.Form = spec.inputs.model_copy(
        update={"sections": [s for s in sections if s.fields]}
    )
    return form


async def describe(
    s: AsyncSession, spec: PageSpec, component_id: str, params: Params
) -> dict[str, Any]:
    c = component(spec, component_id)
    _, process_spec = await _process(s, c)
    _, asked = _split(process_spec, c, params)
    form = _asked_form(process_spec, asked)
    return {
        "process_id": c.process_id,
        "name": process_spec.name,
        "description": process_spec.description,
        "form": None if form is None else form.model_dump(),
    }


async def _shown_on_page(
    s: AsyncSession, spec: PageSpec, object_id: str, record_id: str, params: Params
) -> bool:
    """Czy strona sama pokazuje ten rekord: komponent tego obiektu, którego filtr rekord spełnia."""
    try:
        obj = await objects.get_live(s, object_id)
        rec = await objects.records.get_record(s, obj, record_id)
    except NotFound:
        return False
    return any(
        c.object_id == object_id
        and c.type in ("table", "timeline", "record", "form")
        and not (c.type == "form" and c.form_mode == "create")
        and objects.records.matches(_filters(c.filters, params), rec.data)
        for c in spec.components
    )


async def _check_records(
    s: AsyncSession,
    me: Principal,
    spec: PageSpec,
    process_spec: Any,
    params: Params,
    given: dict[str, Any],
    mapped: dict[str, str],
) -> None:
    """Bez prawa do danych obiektów nie da się wskazać procesowi dowolnego rekordu: z linku tylko taki, który
    strona sama pokazuje."""
    if me.can(Permission.RECORD_VIEW):
        return
    for f in process_spec.inputs.input_fields():
        if f.type != "record":
            continue
        typed = (
            isinstance(given.get(f.key), str) and given[f.key] and not given[f.key].startswith("{")
        )
        linked = f.key in mapped and not await _shown_on_page(
            s, spec, f.object_id, mapped[f.key], params
        )
        if typed or linked:
            raise DomainError(
                "pages.record_forbidden",
                "Nie masz dostępu do tego rekordu.",
                status_code=403,
            )


async def start(
    s: AsyncSession,
    runner: engine.Engine,
    me: Principal,
    page: Page,
    spec: PageSpec,
    component_id: str,
    params: Params,
    values: dict[str, Any],
) -> dict[str, Any]:
    c = component(spec, component_id)
    process, process_spec = await _process(s, c)
    mapped, asked = _split(process_spec, c, params)
    unknown = sorted(set(values) - asked)
    if unknown:
        raise ValidationFailed(
            "Popraw dane procesu.",
            [
                Issue("pages.process_input", f"Nie można podać parametru „{k}”.", f"values.{k}")
                for k in unknown
            ],
        )
    await _check_records(s, me, spec, process_spec, params, values, mapped)
    actor = replace(
        me,
        permissions=me.permissions | {str(Permission.PROCESS_RUN)},
        shared_ids=me.shared_ids | {process.id},
        hidden_ids=me.hidden_ids - {process.id},
    )
    page_id, page_name, process_id = page.id, page.name, process.id
    run = await runner.start(
        s,
        actor,
        process_id,
        values={**values, **mapped},
        source={"kind": "manual", "label": page_name},
        delegated=True,
    )
    run_id = run.id
    audit.record(
        s,
        action="page.run_process",
        actor_type=audit.ActorType.USER,
        actor_id=me.user_id,
        target_type="page",
        target_id=page_id,
        data={"name": page_name, "component": c.id, "process": process_id, "run": run_id},
    )
    await s.commit()
    return {"run_id": run_id, "can_open": me.can(Permission.PROCESS_RUN)}

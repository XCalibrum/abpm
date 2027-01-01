# SPDX-License-Identifier: LicenseRef-ABPM
"""A22 — definicje obiektów: CRUD, wersje, walidacja zmian typu pól, audyt ``object.*``."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.filter_expr import FilterGroup
from app.core.revision import revision
from app.core.text import contains
from modules import audit, forms
from modules.identity import Principal, access
from modules.objects import access as object_access
from modules.objects import external, indexing, records
from modules.objects.models import ObjectDef, ObjectDefVersion
from modules.objects.spec import (
    COMPATIBLE,
    MAX_OBJECTS,
    Booking,
    External,
    ObjectSpec,
    RecordLayout,
    ValidationRule,
    booking_problem,
    rule_problem,
)


def to_spec(obj: ObjectDef) -> ObjectSpec:
    """Specyfikacja do edycji: bez pól ukrytych (usuniętych wcześniej), układy bez usuniętych pól."""
    fields = [f for f in obj.fields if not f.get("hidden")]
    return ObjectSpec.model_validate(
        {
            "name": obj.name,
            "description": obj.description,
            "fields": fields,
            "sections": obj.sections,
            "layouts": _pruned(obj.layouts, fields),
            "booking": booking_of(obj, fields),
            "external": obj.external,
            # reguła wskazująca usunięte pole nie działa, więc wraca jako wyłączona
            "rules": [
                {
                    **{k: v for k, v in r.items() if k != "problem"},
                    "active": r["active"] and not r["problem"],
                }
                for r in rules_of(obj, fields)
            ]
            if obj.rules
            else [],
        }
    )


def rules_of(obj: ObjectDef, fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reguły walidacji z dopiskiem ``problem``: dlaczego reguła nie działa na tych polach (pusty = działa)."""
    keys = {f["key"] for f in fields}
    rules = [ValidationRule.model_validate(r) for r in obj.rules or []]
    return [{**r.model_dump(), "problem": rule_problem(r, keys) or ""} for r in rules]


def _check_rules(spec: ObjectSpec, keys: set[str]) -> None:
    """Włączona reguła musi wskazywać istniejące pola."""
    issues = [
        Issue("objects.bad_rule", problem, f"rules.{i}")
        for i, r in enumerate(spec.rules or [])
        if r.active and (problem := rule_problem(r, keys))
    ]
    if issues:
        raise ValidationFailed(issues[0].message, issues)


def _rules(spec: ObjectSpec) -> list[dict[str, Any]] | None:
    return [x.model_dump() for x in spec.rules] if spec.rules else None


def booking_of(obj: ObjectDef, fields: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Reguła rezerwacji pasująca do tych pól (po usunięciu albo zmianie pola przestaje obowiązywać)."""
    if not obj.booking or not obj.booking.get("start_field"):
        return None
    rule = Booking.model_validate(obj.booking)
    return None if booking_problem(rule, fields) else rule.model_dump()


def _booking(rule: Booking | None) -> dict[str, Any] | None:
    return rule.model_dump() if rule is not None and rule.start_field else None


def _pruned(
    layouts: list[dict[str, Any]] | None, fields: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Układy bez pól, których już nie ma w definicji (usunięte pole znika z układu). Warunek używający takiego pola
    (albo pola, które stało się poufne) przestaje działać w całości, żeby układ nie pokazywał się częściej niż miał."""
    keys = {f["key"] for f in fields}
    testable = {f["key"] for f in fields if f.get("type") != "file" and not f.get("confidential")}
    out = []
    for x in layouts or []:
        when = FilterGroup.model_validate(x.get("when") or {})
        usable = all(c.field in testable for c in filter_expr.conditions(when))
        out.append(
            {
                **x,
                "when": when.model_dump() if usable else FilterGroup().model_dump(),
                "sections": [
                    {**sec, "fields": [k for k in sec.get("fields", []) if k in keys]}
                    for sec in x.get("sections", [])
                ],
            }
        )
    return out


def _sections(spec: ObjectSpec) -> list[dict[str, Any]] | None:
    return [x.model_dump() for x in spec.sections] if spec.sections is not None else None


def _layouts(spec: ObjectSpec) -> list[dict[str, Any]] | None:
    return [x.model_dump() for x in spec.layouts] if spec.layouts is not None else None


def layout_sections(
    obj: ObjectDef, key: str = "", data: dict[str, Any] | None = None
) -> list[dict[str, Any]] | None:
    """Sekcje układu rekordu ``[{title, columns, keys}]``: wskazany kluczem albo, dla pustego klucza, pierwszy z
    warunkiem spełnionym przez ``data`` rekordu, a bez takiego domyślny. ``None`` = układ z pól obiektu."""
    layouts = obj.layouts or []
    if key:
        found = next((x for x in layouts if x.get("key") == key), None)
    else:
        found = _matching(obj, data or {}) or next((x for x in layouts if x.get("default")), None)
    if found is None:
        return None
    return [
        {
            "title": sec.get("title", ""),
            "columns": sec.get("columns", 2),
            "keys": list(sec.get("fields", [])),
        }
        for sec in found.get("sections", [])
    ]


def _matching(obj: ObjectDef, data: dict[str, Any]) -> dict[str, Any] | None:
    """Pierwszy układ, którego niepusty warunek pasuje do rekordu (pole tak/nie bez wartości to „nie”)."""
    fields = [f for f in obj.fields if not f.get("hidden")]
    values = {**{f["key"]: False for f in fields if f.get("type") == "boolean"}, **data}
    for x in _pruned(obj.layouts, fields):
        when = FilterGroup.model_validate(x["when"])
        if not when.empty and records.matches(when, values):
            return x
    return None


def layout_keys(obj: ObjectDef) -> set[str]:
    return {str(x.get("key")) for x in obj.layouts or []}


def _option(o: Any) -> Any:
    return {"key": o, "label": o, "tone": ""} if isinstance(o, str) else o


def upgrade_fields(fields: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Stary zapis opcji ``["A", "B"]`` (sprzed kluczy) jako ``{key, label}``, jak przy zapisie (spec._legacy_options).
    Bez tego formularz rekordu i wektory dostają napisy zamiast opcji."""
    return [
        {**f, "options": [_option(o) for o in f["options"]]}
        if any(isinstance(o, str) for o in f.get("options") or [])
        else f
        for f in fields
    ]


def content(obj: ObjectDef) -> dict[str, Any]:
    """Treść podmieniana przez zapis definicji. Układy rekordu zapisują się osobno i mają własną wersję."""
    return {
        "key": obj.key,
        "name": obj.name,
        "description": obj.description,
        "fields": obj.fields,
        "sections": obj.sections,
    }


def layouts_content(obj: ObjectDef) -> Any:
    return obj.layouts or []


def rules_content(obj: ObjectDef) -> Any:
    return obj.rules or []


def to_dict(obj: ObjectDef) -> dict[str, Any]:
    return {
        "id": obj.id,
        "key": obj.key,
        "name": obj.name,
        "description": obj.description,
        "folder_id": obj.folder_id,
        "api_enabled": bool(obj.api_enabled),
        "fields": upgrade_fields([f for f in obj.fields if not f.get("hidden")]),
        "sections": obj.sections,
        "layouts": _pruned(obj.layouts, [f for f in obj.fields if not f.get("hidden")]),
        "booking": booking_of(obj, [f for f in obj.fields if not f.get("hidden")]),
        "rules": rules_of(obj, [f for f in obj.fields if not f.get("hidden")]),
        "external": obj.external,
        "version": obj.version,
        "published_version": obj.published_version,
        "has_unpublished_changes": has_unpublished_changes(obj),
        "owner_id": obj.owner_id,
        "visibility": obj.visibility,
        "created_at": obj.created_at.isoformat(),
        "updated_at": obj.updated_at.isoformat(),
        "revision": revision(content(obj)),
        "layouts_revision": revision(layouts_content(obj)),
        "rules_revision": revision(rules_content(obj)),
    }


def summary(obj: ObjectDef) -> dict[str, Any]:
    d = to_dict(obj)
    d["field_count"] = len(d["fields"])
    del d["fields"]
    return d


def _audit(s: AsyncSession, actor: Principal, action: str, obj: ObjectDef, **data: Any) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="object",
        target_id=obj.id,
        data={"name": obj.name, "version": obj.version, **data},
    )


async def get(s: AsyncSession, object_id: str) -> ObjectDef:
    obj = await s.get(ObjectDef, object_id)
    if obj is None:
        raise NotFound("obiekt", object_id)
    return obj


async def search(
    s: AsyncSession,
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    folder_id: str | None = None,
    *,
    api_only: bool = False,
    ids: list[str] | None = None,
    viewer: Principal | None = None,
) -> tuple[list[ObjectDef], int]:
    """Obiekty po nazwie, opcjonalnie z jednego folderu (``root`` to poziom główny)."""
    stmt = select(ObjectDef).order_by(func.lower(ObjectDef.name))
    if folder_id == "root":
        stmt = stmt.where(ObjectDef.folder_id.is_(None))
    elif folder_id:
        stmt = stmt.where(ObjectDef.folder_id == folder_id)
    if q.strip():
        stmt = stmt.where(or_(contains(ObjectDef.name, q), contains(ObjectDef.key, q)))
    if api_only:
        stmt = stmt.where(ObjectDef.api_enabled.is_(True))
    if ids is not None:
        stmt = stmt.where(ObjectDef.id.in_(ids))
    if viewer is not None and (clause := access.visible_clause(ObjectDef, viewer)) is not None:
        stmt = stmt.where(clause)
    rows = list(await s.scalars(stmt))
    return rows[offset : offset + limit], len(rows)


async def _check_name(s: AsyncSession, spec: ObjectSpec, except_id: str | None) -> None:
    stmt = select(ObjectDef.id).where(func.lower(ObjectDef.name) == spec.name.lower())
    if except_id:
        stmt = stmt.where(ObjectDef.id != except_id)
    if await s.scalar(stmt):
        raise Conflict("objects.exists", "Obiekt o tej nazwie już istnieje.")


async def _unique_key(s: AsyncSession, name: str) -> str:
    base, n = forms.slugify(name, "obiekt"), 1
    key = base
    while await s.scalar(select(ObjectDef.id).where(ObjectDef.key == key)):
        n += 1
        key = f"{base[:36]}_{n}"
    return key


def _check_type_changes(before: list[dict[str, Any]], spec: ObjectSpec) -> None:
    """Typ istniejącego pola wolno zmienić tylko na zgodny (ADR-002 pkt 7)."""
    old = {f["key"]: f for f in before if not f.get("hidden")}
    issues = [
        Issue(
            "objects.type_change",
            f"Pola „{f.label}” nie można zmienić z typu {old[f.key]['type']} na {f.type}.",
            f"fields.{i}.type",
        )
        for i, f in enumerate(spec.fields)
        if f.key in old
        and f.type != old[f.key]["type"]
        and f.type not in COMPATIBLE.get(old[f.key]["type"], frozenset())
    ]
    issues += [
        Issue(
            "objects.type_change",
            f"Pola „{f.label}” nie można zmienić z daty na datę z godziną ani odwrotnie. Dodaj nowe pole.",
            f"fields.{i}.date_format",
        )
        for i, f in enumerate(spec.fields)
        if f.key in old
        and f.type == old[f.key]["type"] == "date"
        and f.date_format != old[f.key].get("date_format", "date")
    ]
    if issues:
        raise ValidationFailed("Popraw pola obiektu.", issues)


def _check_hidden_keys(before: list[dict[str, Any]], spec: ObjectSpec) -> None:
    """Klucza pola usuniętego wcześniej nie wolno użyć ponownie dla innego pola (dane w rekordach zostały)."""
    hidden = {f["key"] for f in before if f.get("hidden")}
    issues = [
        Issue(
            "objects.key_reserved",
            f"Klucz „{f.key}” należał do usuniętego pola.",
            f"fields.{i}.key",
        )
        for i, f in enumerate(spec.fields)
        if f.key in hidden
    ]
    if issues:
        raise ValidationFailed("Popraw pola obiektu.", issues)


async def _check_references(
    s: AsyncSession, actor: Principal, spec: ObjectSpec, own_id: str | None, before: Any = None
) -> None:
    """Pole „Odwołanie” musi wskazywać istniejący obiekt (może wskazywać własny)."""
    issues = [
        Issue(
            "objects.bad_ref_object",
            f"Pole „{f.label}” wskazuje nieistniejący obiekt.",
            f"fields.{i}.ref_object",
        )
        for i, f in enumerate(spec.fields)
        if f.type == "reference"
        and f.ref_object != own_id
        and await s.get(ObjectDef, f.ref_object) is None
    ]
    if issues:
        raise ValidationFailed("Popraw pola obiektu.", issues)
    refs = [f.ref_object for f in spec.fields if f.type == "reference" and f.ref_object != own_id]
    await object_access.ensure_usable_refs(s, actor, refs, "fields", before)


def has_unpublished_changes(obj: ObjectDef) -> bool:
    return obj.published_fields is None or obj.published_fields != obj.fields


def live(obj: ObjectDef) -> ObjectDef:
    """Definicja, według której działają rekordy: kopia (poza sesją) z opublikowanymi polami i numerem wersji.
    Obiekt nieopublikowany nie przyjmuje rekordów (409). Kopii nigdy nie dodawaj do sesji."""
    if obj.published_fields is None:
        raise DomainError(
            "objects.not_published",
            f"Obiekt „{obj.name}” nie jest opublikowany. Otwórz go w edytorze i użyj „Opublikuj”.",
            status_code=409,
        )
    return ObjectDef(
        id=obj.id,
        key=obj.key,
        name=obj.name,
        description=obj.description,
        api_enabled=obj.api_enabled,
        fields=upgrade_fields(obj.published_fields),
        sections=obj.sections,
        layouts=obj.layouts,
        booking=obj.booking,
        rules=obj.rules,
        external=obj.external,
        version=obj.published_version or obj.version,
        owner_id=obj.owner_id,
        visibility=obj.visibility,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
    )


async def get_live(s: AsyncSession, object_id: str) -> ObjectDef:
    return live(await get(s, object_id))


async def create(s: AsyncSession, actor: Principal, spec: ObjectSpec) -> ObjectDef:
    """Nowy obiekt to szkic bez wersji. Rekordy przyjmuje dopiero po publikacji."""
    await _check_references(s, actor, spec, None)
    _check_rules(spec, {f.key for f in spec.fields})
    if spec.external is not None:
        _check_external(spec, spec.external)
        await external.verify(s, actor, spec.external, [f.model_dump() for f in spec.fields])
    if (await s.scalar(select(func.count()).select_from(ObjectDef)) or 0) >= MAX_OBJECTS:
        raise Conflict("objects.limit", f"Najwyżej {MAX_OBJECTS} obiektów.")
    await _check_name(s, spec, None)
    if spec.key and await s.scalar(select(ObjectDef.id).where(ObjectDef.key == spec.key)):
        raise ValidationFailed(
            "Popraw obiekt.", [Issue("objects.key_taken", "Taki ApiName już istnieje.", "key")]
        )
    obj = ObjectDef(
        key=spec.key or await _unique_key(s, spec.name),
        name=spec.name,
        description=spec.description,
        fields=[f.model_dump() for f in spec.fields],
        sections=_sections(spec),
        layouts=_layouts(spec),
        booking=_booking(spec.booking),
        rules=_rules(spec),
        external=spec.external.model_dump() if spec.external else None,
        owner_id=actor.user_id,
        version=0,
    )
    s.add(obj)
    await s.flush()
    _audit(s, actor, "object.create", obj, fields=len(obj.fields))
    if obj.external:
        await _external_changed(s, obj.id, obj)
    return obj


async def update(s: AsyncSession, actor: Principal, object_id: str, spec: ObjectSpec) -> ObjectDef:
    """Zapis zmienia tylko szkic. Rekordy i strony działają dalej na wersji opublikowanej."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    old_key = obj.key
    if spec.key and spec.key != obj.key:
        if await s.scalar(select(ObjectDef.id).where(ObjectDef.key == spec.key)):
            raise ValidationFailed(
                "Popraw obiekt.", [Issue("objects.key_taken", "Taki ApiName już istnieje.", "key")]
            )
        history = [k for k in (obj.key_history or []) if k != spec.key]
        obj.key_history = [*history, obj.key]
        obj.key = spec.key
    await _check_name(s, spec, obj.id)
    if (source := external.of(obj)) is not None:
        _check_external(spec, source)
    before = [f.get("ref_object") for f in obj.fields]
    await _check_references(s, actor, spec, obj.id, before)
    if spec.rules is not None:
        _check_rules(spec, {f.key for f in spec.fields})
    visible = [f for f in obj.fields if not f.get("hidden")]
    new_fields = [f.model_dump() for f in spec.fields]
    changed = new_fields != visible
    if changed:
        _check_type_changes(obj.fields, spec)
        _check_hidden_keys(obj.fields, spec)
        # usunięte pola zostają w definicji jako ukryte, więc dane w rekordach nie giną
        kept = {f["key"] for f in new_fields}
        gone = [{**f, "hidden": True} for f in visible if f["key"] not in kept]
        old_hidden = [f for f in obj.fields if f.get("hidden")]
        obj.fields = [*new_fields, *old_hidden, *gone]
    obj.name, obj.description = spec.name, spec.description
    if spec.sections is not None:
        obj.sections = _sections(spec)
    if spec.layouts is not None:
        obj.layouts = _layouts(spec)
    if spec.booking is not None:
        obj.booking = _booking(spec.booking)
    if spec.rules is not None:
        obj.rules = _rules(spec)
    await s.flush()
    moved = {"key_from": old_key, "key_to": obj.key} if obj.key != old_key else {}
    _audit(s, actor, "object.update", obj, changed_fields=changed, **moved)
    return obj


async def set_layouts(
    s: AsyncSession, actor: Principal, object_id: str, layouts: list[RecordLayout]
) -> ObjectDef:
    """Zapis samych układów rekordu: to wygląd, więc działa od razu i nie tworzy wersji ani zmian szkicu."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    current = to_spec(obj).model_dump()
    try:
        spec = ObjectSpec.model_validate({**current, "layouts": [x.model_dump() for x in layouts]})
    except ValidationError as e:
        message = e.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValidationFailed(
            "Popraw układ rekordu.", [Issue("objects.bad_layout", message, "layouts")]
        ) from None
    obj.layouts = _layouts(spec)
    await s.flush()
    _audit(s, actor, "object.update", obj, layouts=len(spec.layouts or []))
    return obj


async def set_rules(
    s: AsyncSession, actor: Principal, object_id: str, rules: list[ValidationRule]
) -> ObjectDef:
    """Zapis samych reguł walidacji: działają od razu, bez wersji i bez zmian szkicu."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    try:
        spec = ObjectSpec.model_validate(
            {"name": obj.name, "rules": [x.model_dump() for x in rules]}
        )
    except ValidationError as e:
        message = e.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValidationFailed(message, [Issue("objects.bad_rule", message, "rules")]) from None
    # pola szkicu i opublikowane: reguła może wskazywać pole dodane przed publikacją
    every = [*obj.fields, *(obj.published_fields or [])]
    _check_rules(spec, {f["key"] for f in every if not f.get("hidden")})
    obj.rules = _rules(spec)
    await s.flush()
    _audit(s, actor, "object.update", obj, rules=len(spec.rules or []))
    return obj


def _check_external(spec: ObjectSpec, source: External) -> None:
    """Obiekt zewnętrzny: pola, które źródło udźwignie, i bez reguły rezerwacji (nie ma blokady terminu)."""
    external.check_fields(source, spec.fields)
    if spec.booking is not None and spec.booking.start_field:
        raise ValidationFailed(
            "Popraw rezerwacje.",
            [
                Issue(
                    "objects.bad_booking",
                    "Obiekt zewnętrzny nie pilnuje rezerwacji, bo inne programy też zapisują do jego systemu.",
                    "booking",
                )
            ],
        )


async def set_external(
    s: AsyncSession, actor: Principal, object_id: str, source: External
) -> ObjectDef:
    """Zmienia źródło i prawa zapisu obiektu zewnętrznego. Działa od razu. Zwykłego obiektu nie da się przerobić na
    zewnętrzny ani odwrotnie, bo jego rekordy zostałyby po drugiej stronie."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    if not obj.external:
        raise Conflict("objects.not_external", "Ten obiekt trzyma rekordy w XBPM.")
    external.check_fields(source, to_spec(obj).fields)
    await external.verify(s, actor, source, obj.published_fields or obj.fields)
    obj.external = source.model_dump()
    await s.flush()
    _audit(s, actor, "object.update", obj, external=obj.external)
    await _external_changed(s, obj.id, obj)
    return obj


async def set_booking(
    s: AsyncSession, actor: Principal, object_id: str, rule: Booking
) -> ObjectDef:
    """Włącza, zmienia albo wyłącza regułę rezerwacji. Działa od razu, więc pola muszą być opublikowane."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    if rule.start_field and (source := external.of(obj)) is not None:
        _check_external(to_spec(obj).model_copy(update={"booking": rule}), source)
    if rule.start_field:
        problem = booking_problem(rule, upgrade_fields(live(obj).fields))
        if problem:
            raise ValidationFailed(
                "Popraw rezerwacje.", [Issue("objects.bad_booking", problem, "booking")]
            )
    obj.booking = _booking(rule)
    await s.flush()
    _audit(s, actor, "object.update", obj, booking=obj.booking)
    return obj


async def set_api(s: AsyncSession, actor: Principal, object_id: str, enabled: bool) -> ObjectDef:
    """Włącza albo wyłącza pobieranie rekordów obiektu przez API zewnętrzne."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    if obj.api_enabled != enabled:
        obj.api_enabled = enabled
        _audit(s, actor, "object.api_on" if enabled else "object.api_off", obj)
    return obj


async def ids_by_key(s: AsyncSession) -> dict[str, str]:
    """ApiName → id obiektu, także dawne klucze (pakiety i pliki stron sprzed zmiany ApiName).
    Obecny klucz innego obiektu ma pierwszeństwo przed czyimś dawnym."""
    rows = list(await s.scalars(select(ObjectDef)))
    out = {k: o.id for o in rows for k in (o.key_history or [])}
    out.update({o.key: o.id for o in rows})
    return out


async def publish(s: AsyncSession, actor: Principal, object_id: str, note: str = "") -> ObjectDef:
    """Szkic pól staje się nową wersją, według której działają rekordy. Zmiana typu pola musi być zgodna z
    opublikowaną wersją (dane już zapisane). Zmiana pól filtrowalnych przebudowuje indeks."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    if not has_unpublished_changes(obj):
        raise Conflict("objects.nothing_to_publish", "Szkic nie różni się od opublikowanej wersji.")
    before_index: dict[str, str] = {}
    previous = [dict(f) for f in obj.published_fields] if obj.published_fields is not None else None
    if obj.published_fields is not None:
        _check_type_changes(obj.published_fields, to_spec(obj))
        before_index = {k: f["type"] for k, f in indexing.indexed_fields(live(obj)).items()}
    obj.version += 1
    obj.published_version = obj.version
    obj.published_fields = [dict(f) for f in obj.fields]
    s.add(
        ObjectDefVersion(
            object_id=obj.id,
            version=obj.version,
            fields=obj.fields,
            note=note.strip()[:500],
            created_by=actor.user_id,
        )
    )
    await s.flush()
    if before_index != {k: f["type"] for k, f in indexing.indexed_fields(live(obj)).items()}:
        await indexing.reindex_object(s, live(obj))
    before_secret = {f["key"] for f in (previous or []) if f.get("confidential")}
    if before_secret != records.confidential_keys(live(obj)):
        # włączenie „Poufne” szyfruje zapisane wartości, wyłączenie je odszyfrowuje
        await records.reseal_records(s, live(obj))
    _audit(s, actor, "object.publish", obj, version=obj.version)
    return obj


async def restore(s: AsyncSession, actor: Principal, object_id: str, version: int) -> ObjectDef:
    """Pola wybranej wersji trafiają do szkicu. Niczego nie publikuje."""
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    row = await s.scalar(
        select(ObjectDefVersion).where(
            ObjectDefVersion.object_id == object_id, ObjectDefVersion.version == version
        )
    )
    if row is None:
        raise NotFound("wersja obiektu", f"{object_id}@{version}")
    obj.fields = [dict(f) for f in row.fields]
    _audit(s, actor, "object.restore", obj, from_version=version)
    return obj


async def discard_draft(s: AsyncSession, actor: Principal, object_id: str) -> ObjectDef:
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    if obj.published_fields is None:
        raise Conflict("objects.not_published", "Obiekt nie ma opublikowanej wersji.")
    obj.fields = [dict(f) for f in obj.published_fields]
    _audit(s, actor, "object.discard_draft", obj)
    return obj


#: po zmianie źródła obiektu zewnętrznego (utworzenie, zmiana, usunięcie: ``None``), bez ``commit``. Wyzwalacze
#: zakładają tu albo usuwają usługę „Rekord zewnętrzny” (``app/wiring.py``)
EXTERNAL_HOOKS: list[Callable[[AsyncSession, str, ObjectDef | None], Awaitable[None]]] = []


async def _external_changed(s: AsyncSession, object_id: str, obj: ObjectDef | None) -> None:
    for hook in EXTERNAL_HOOKS:
        await hook(s, object_id, obj)


async def delete(s: AsyncSession, actor: Principal, object_id: str) -> None:
    obj = await get(s, object_id)
    object_access.ensure_edit(actor, obj)
    _audit(s, actor, "object.delete", obj)
    if obj.external:
        await _external_changed(s, obj.id, None)
    await s.delete(obj)


async def versions(s: AsyncSession, object_id: str) -> list[ObjectDefVersion]:
    await get(s, object_id)
    return list(
        await s.scalars(
            select(ObjectDefVersion)
            .where(ObjectDefVersion.object_id == object_id)
            .order_by(ObjectDefVersion.version.desc())
        )
    )

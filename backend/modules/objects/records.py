# SPDX-License-Identifier: LicenseRef-ABPM
"""Rekordy obiektów: walidacja przez definicję (typy z ``forms``), unikalność, filtry, sortowanie, upsert, CSV."""

from __future__ import annotations

import csv
import io
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import ColumnElement, and_, event, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified, set_committed_value

from app.core import crypto, filter_expr, taint, world
from app.core.db import utcnow
from app.core.errors import Conflict, Issue, NotFound, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from app.core.text import ulower
from modules import audit, files, forms
from modules.identity import new_id
from modules.objects import external, indexing, locks, overlay, scan, values
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.spec import MAX_RECORDS, ObjectField

Op = Literal["eq", "ne", "gt", "gte", "lt", "lte", "contains"]
MAX_SCAN = MAX_RECORDS
MAX_EXPORT = 10_000


@dataclass(frozen=True)
class RecordChange:
    """Utworzenie albo zmiana rekordu (dla wyzwalaczy rekordów). ``changed``: klucze pól o innej wartości niż
    przed zapisem, ``run_id``: przebieg procesu, który zapisał rekord."""

    object_id: str
    record_id: str
    kind: Literal["create", "update"]
    changed: frozenset[str]
    run_id: str | None
    actor_id: str


#: wołane w tej samej sesji po każdym utworzeniu i zmianie rekordu (np. wyzwalacze rekordów A34, wpięte w ``wiring``)
CHANGE_HOOKS: list[Callable[[AsyncSession, RecordChange], Awaitable[None]]] = []


async def _notify(s: AsyncSession, change: RecordChange) -> None:
    world.forbid("objects.hooks", "Bliźniak nie uruchamia wyzwalaczy rekordów.")
    for hook in CHANGE_HOOKS:
        await hook(s, change)


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(min_length=1, max_length=40)
    op: Op = "eq"
    value: Any = None
    #: 0 = osobny warunek (I); ta sama liczba > 0 łączy warunki w grupę, z której wystarczy jeden (LUB)
    group: int = Field(default=0, ge=0, le=20)


def _form_field(f: ObjectField | dict[str, Any]) -> forms.FormField:
    d = f if isinstance(f, dict) else f.model_dump()
    return forms.FormField(
        key=d["key"],
        label=d["label"],
        type="text" if d["type"] == "reference" else d["type"],
        required=d["required"],
        options=d.get("options", []),
        date_format=d.get("date_format", "date"),
    )


def _visible(obj: ObjectDef) -> list[dict[str, Any]]:
    return [f for f in obj.fields if not f.get("hidden")]


def to_form(obj: ObjectDef, data: dict[str, Any] | None = None) -> forms.Form:
    """Definicja obiektu jako formularz: walidacja wartości idzie tą samą drogą co odpowiedzi człowieka."""
    sections: dict[str, list[forms.FormField]] = {}
    for f in _visible(obj):
        if f["type"] == "file":
            continue  # pliki sprawdza ``_files`` (opis i prawo do pliku)
        field = _form_field(f)
        # lista zależna albo typ nie zostawia żadnej opcji: nie ma czego wymagać
        if field.required and data is not None and values.allowed(obj, f["key"], data) == set():
            field.required = False
        sections.setdefault(str(f.get("section") or ""), []).append(field)
    ordered = [(title, fields) for title, fields in sections.items()]
    return forms.Form(
        sections=[
            forms.FormSection(title=title, columns=1, fields=fields) for title, fields in ordered
        ]
        or [forms.FormSection(fields=[])]
    )


def _context(object_id: str, key: str, record_id: str | None = None) -> str:
    """Kontekst szyfrowania pola: z id rekordu wartości nie da się przenieść do innego rekordu w bazie. Bez id to
    zapis sprzed tej zmiany (odczyt go rozumie, ``reseal_records`` przepisuje na nowy)."""
    return f"object:{object_id}:{record_id}:{key}" if record_id else f"object:{object_id}:{key}"


def _unseal(object_id: str, key: str, value: Any, record_id: str | None) -> Any:
    if record_id:
        try:
            return crypto.unseal(value, _context(object_id, key, record_id))
        except ValueError:
            pass  # zapis bez id rekordu
    return crypto.unseal(value, _context(object_id, key))


def confidential_keys(obj: ObjectDef) -> set[str]:
    return {f["key"] for f in obj.fields or [] if f.get("confidential")}


def seal_values(obj: ObjectDef, data: dict[str, Any], record_id: str) -> dict[str, Any]:
    """Dane do zapisu w bazie: wartości pól poufnych zaszyfrowane (puste zostają puste)."""
    keys = confidential_keys(obj)
    return {
        k: crypto.seal(v, _context(obj.id, k, record_id))
        if k in keys and v not in (None, "") and not crypto.is_sealed(v)
        else v
        for k, v in data.items()
    }


def open_values(
    object_id: str, data: dict[str, Any] | None, record_id: str | None = None
) -> dict[str, Any]:
    """Dane rekordu z odszyfrowanymi wartościami (każda zaszyfrowana wartość, także pola, które przestało być poufne)."""
    return {
        k: _unseal(object_id, k, v, record_id) if crypto.is_sealed(v) else v
        for k, v in (data or {}).items()
    }


async def _persist(
    s: AsyncSession, obj: ObjectDef, rec: ObjectRecord, plain: dict[str, Any]
) -> None:
    """Zapis do bazy z szyfrowaniem pól poufnych. W pamięci zostaje tekst jawny (bez ponownego zapisu)."""
    world.forbid("db:object_records", "Bliźniak nie zapisuje rekordów w bazie.")
    if not rec.id:
        rec.id = new_id()
    rec.data = seal_values(obj, plain, rec.id)
    # w pamięci rekord trzyma tekst jawny, więc bez tego zmiana szyfrowania mogłaby nie trafić do bazy
    flag_modified(rec, "data")
    await s.flush()
    set_committed_value(rec, "data", plain)


@event.listens_for(ObjectRecord, "load")
def _opened_on_load(rec: ObjectRecord, _context_: Any) -> None:
    """Każdy odczyt rekordu z bazy dostaje odszyfrowane dane (lista, strony, silnik, eksport)."""
    if any(crypto.is_sealed(v) for v in (rec.data or {}).values()):
        set_committed_value(rec, "data", open_values(rec.object_id, rec.data, rec.id))


@event.listens_for(ObjectRecord, "refresh")
def _opened_on_refresh(rec: ObjectRecord, _context_: Any, _attrs: Any) -> None:
    _opened_on_load(rec, _context_)


CONFIDENTIAL_MASK = "[POUFNE]"


def masked(obj: ObjectDef, data: dict[str, Any]) -> dict[str, Any]:
    """Dane rekordu dla agenta i promptu: pola poufne zawsze jako ``[POUFNE]`` (bez wykrywania, przed anonimizatorem)."""
    keys = confidential_keys(obj)
    return {
        k: CONFIDENTIAL_MASK if k in keys and v not in (None, "") else v for k, v in data.items()
    }


async def reseal_records(s: AsyncSession, obj: ObjectDef) -> int:
    """Po zmianie pól poufnych: każdy rekord zapisany na nowo (szyfrowanie albo odszyfrowanie). Liczba rekordów."""
    rows = list(await s.scalars(select(ObjectRecord).where(ObjectRecord.object_id == obj.id)))
    for rec in rows:
        await _persist(s, obj, rec, open_values(rec.object_id, rec.data, rec.id))
    return len(rows)


async def reseal_confidential(s: AsyncSession) -> int:
    """Rekordy wszystkich obiektów z polami poufnymi zapisane na nowo (bieżący klucz, kontekst z id rekordu),
    porcja na obiekt. Liczba rekordów. Używa tego rotacja klucza."""
    changed = 0
    for obj in list(await s.scalars(select(ObjectDef))):
        if confidential_keys(obj):
            changed += await reseal_records(s, obj)
            await s.commit()
    return changed


def record_dict(rec: ObjectRecord) -> dict[str, Any]:
    return {
        "id": rec.id,
        "object_id": rec.object_id,
        "def_version": rec.def_version,
        "data": open_values(rec.object_id, rec.data, rec.id),
        "created_by": rec.created_by,
        "created_at": rec.created_at.isoformat(),
        "updated_at": rec.updated_at.isoformat(),
    }


async def _live(s: AsyncSession, object_id: str) -> list[ObjectRecord]:
    return list(
        await s.scalars(
            select(ObjectRecord)
            .where(ObjectRecord.object_id == object_id, ObjectRecord.deleted_at.is_(None))
            .order_by(ObjectRecord.created_at, ObjectRecord.id)
            .limit(MAX_SCAN)
        )
    )


def _norm(value: Any) -> Any:
    return value.strip().lower() if isinstance(value, str) else value


async def _check_unique(
    s: AsyncSession, obj: ObjectDef, data: dict[str, Any], except_id: str | None
) -> None:
    """Unikalność pól oznaczonych „unikalne”: wyszukanie w indeksie, bez skanu rekordów."""
    issues: list[Issue] = []
    for f in _visible(obj):
        value = data.get(f["key"])
        if not f.get("unique") or value in (None, ""):
            continue
        if await indexing.find_by_value(s, obj, f["key"], value, except_id):
            issues.append(
                Issue(
                    "objects.duplicate",
                    f"{f['label']}: rekord z tą wartością już istnieje.",
                    f"data.{f['key']}",
                )
            )
    if issues:
        raise ValidationFailed("Popraw dane rekordu.", issues)


def _validated(obj: ObjectDef, data: dict[str, Any], base: dict[str, Any] | None) -> dict[str, Any]:
    """Wartości zgodne z typami. Przy edycji pola nieprzysłane zostają, ukryte pola nigdy nie giną."""
    merged = {**(base or {}), **data} if base is not None else dict(data)
    unknown = set(data) - {f["key"] for f in _visible(obj)}
    if unknown:
        raise ValidationFailed(
            "Popraw dane rekordu.",
            [
                Issue("objects.unknown_field", f"Nieznane pole „{k}”.", f"data.{k}")
                for k in sorted(unknown)
            ],
        )
    clean, issues = forms.validate_values(to_form(obj, merged), merged)
    all_issues = [Issue(i.code, i.message, i.path or "data") for i in issues]
    for f in _visible(obj):
        if f["type"] != "file":
            continue
        value = merged.get(f["key"])
        if value in (None, "", {}):
            if f.get("required"):
                all_issues.append(
                    Issue("objects.required", f"{f['label']}: dodaj plik.", f"data.{f['key']}")
                )
            continue
        fid = files.file_id(value)
        if fid is None:
            all_issues.append(
                Issue(
                    "objects.bad_file",
                    f"{f['label']}: oczekiwano pliku (opis z id albo wynik usługi z plikiem).",
                    f"data.{f['key']}",
                )
            )
            continue
        clean[f["key"]] = {"id": fid}  # pełny opis uzupełnia ``_resolve_files``
    if all_issues:
        raise ValidationFailed("Popraw dane rekordu.", all_issues)
    hidden = {k: v for k, v in (base or {}).items() if k not in {f["key"] for f in _visible(obj)}}
    return {**hidden, **clean}


async def _resolve_files(s: AsyncSession, obj: ObjectDef, data: dict[str, Any]) -> None:
    """Pola „Plik”: plik musi istnieć w magazynie, w rekordzie zostaje jego opis (nazwa, typ, rozmiar)."""
    issues: list[Issue] = []
    for f in _visible(obj):
        value = data.get(f["key"])
        if f["type"] != "file" or not isinstance(value, dict):
            continue
        stored = await s.get(files.StoredFile, value["id"])
        if stored is None:
            issues.append(
                Issue("objects.bad_file", f"{f['label']}: plik nie istnieje.", f"data.{f['key']}")
            )
        else:
            data[f["key"]] = files.ref(stored)
    if issues:
        raise ValidationFailed("Popraw dane rekordu.", issues)


def _bad_reference(f: dict[str, Any]) -> Issue:
    return Issue(
        "objects.bad_reference",
        f"{f['label']}: wskazany rekord nie istnieje.",
        f"data.{f['key']}",
    )


async def _check_references(s: AsyncSession, obj: ObjectDef, data: dict[str, Any]) -> None:
    """Pola „Odwołanie”: wskazany rekord musi istnieć w obiekcie docelowym (i nie być usunięty)."""
    issues: list[Issue] = []
    for f in _visible(obj):
        value = data.get(f["key"])
        if f["type"] != "reference" or value in (None, ""):
            continue
        target = await s.get(ObjectDef, f.get("ref_object", ""))
        if target is not None and target.external:
            try:
                await external.get(s, target, str(value))
            except NotFound:
                issues.append(_bad_reference(f))
            continue
        found = await s.scalar(
            select(ObjectRecord.id).where(
                ObjectRecord.id == str(value),
                ObjectRecord.object_id == f.get("ref_object", ""),
                ObjectRecord.deleted_at.is_(None),
            )
        )
        alive, touched = await overlay.live_ids(s, f.get("ref_object", ""), {str(value)})
        if touched:
            found = str(value) if alive else None
        if found is None:
            issues.append(_bad_reference(f))
    if issues:
        raise ValidationFailed("Popraw dane rekordu.", issues)


def _title_key(obj: ObjectDef) -> str | None:
    """Pole, którego wartość nazywa rekord w odwołaniach: pierwsze tekstowe (potem liczbowe) pole obiektu."""
    fields = _visible(obj)
    if obj.external:  # kolumna klucza to zwykle kod albo numer, nazwa stoi obok
        key = set(obj.external.get("key") or [])
        fields.sort(key=lambda f: (f.get("column") or f["key"]) in key)
    for kinds in (("text",), ("textarea", "number", "date", "choice")):
        for f in fields:
            if f["type"] in kinds:
                return str(f["key"])
    return None


title_key = _title_key


#: obiekty, których tytułów rekordów nie pokazywać w tym żądaniu (strony: to, czego nie widzi autor)
HIDDEN_OBJECTS: ContextVar[frozenset[str]] = ContextVar("hidden_objects", default=frozenset())


async def labels_for(
    s: AsyncSession,
    obj: ObjectDef,
    recs: list[ObjectRecord],
    visible: Callable[[ObjectDef], bool] | None = None,
) -> dict[str, dict[str, str]]:
    """Dla pól „Odwołanie”: ``{klucz pola: {id rekordu: nazwa rekordu}}`` do pokazania zamiast identyfikatora."""
    out: dict[str, dict[str, str]] = {}
    for f in _visible(obj):
        if f["type"] != "reference":
            continue
        ids = {str(r.data[f["key"]]) for r in recs if r.data.get(f["key"])}
        target = await s.get(ObjectDef, f.get("ref_object", "")) if ids else None
        names: dict[str, str] = {}
        if target is not None and (
            target.id in HIDDEN_OBJECTS.get() or (visible is not None and not visible(target))
        ):
            target = None  # tytuły rekordów cudzego prywatnego obiektu zostają ukryte
        if target is not None and target.external:
            key = _title_key(target)
            for i, r in (await external.by_ids(s, target, ids)).items():
                names[i] = str((key and r.data.get(key)) or i)
        elif target is not None:
            key = _title_key(target)
            rows = await s.scalars(
                select(ObjectRecord).where(
                    ObjectRecord.id.in_(ids), ObjectRecord.object_id == target.id
                )
            )
            layer = overlay.active()
            shadows = await layer.all(s, target.id) if layer is not None else {}
            named = {r.id: r.data for r in rows} | {
                k: v.data for k, v in shadows.items() if k in ids
            }
            names = {i: str(d.get(key) or i) if key else i for i, d in named.items()}
        out[f["key"]] = {i: names.get(i, i) for i in ids}
    return out


def _audit(
    s: AsyncSession, actor_id: str, action: str, rec: ObjectRecord, run_id: str | None
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.AGENT if run_id else audit.ActorType.USER,
        actor_id=actor_id,
        run_id=run_id,
        target_type="object_record",
        target_id=rec.id,
        data={"object_id": rec.object_id},
    )


MAX_AUDITED_READS = 50


def audit_read(
    s: AsyncSession,
    obj: ObjectDef,
    record_ids: list[str],
    *,
    actor_id: str,
    run_id: str | None = None,
    via: str = "user",
    agent_run_id: str | None = None,
    process: str | None = None,
) -> None:
    """Ślad odczytu rekordów (kto, kiedy, z którego przebiegu procesu), np. dla audytu bezpieczeństwa. Jeden wpis na
    rekord, najwyżej ``MAX_AUDITED_READS`` na odczyt. ``via``: ``step`` (krok „Odczytaj rekordy”), ``agent``
    (narzędzie agenta), ``context`` (rekord dołączony do rozmowy albo startu), ``api`` (pobranie przez API
    zewnętrzne) lub ``user``."""
    actor_type = (
        audit.ActorType.AGENT
        if via in ("step", "agent")
        else audit.ActorType.API
        if via == "api"
        else audit.ActorType.USER
    )
    for record_id in record_ids[:MAX_AUDITED_READS]:
        audit.record(
            s,
            action="object_record.read",
            actor_type=actor_type,
            actor_id=actor_id,
            run_id=run_id,
            target_type="object_record",
            target_id=external.audit_id(record_id),
            data={
                "object_id": obj.id,
                "object": obj.name,
                "via": via,
                **({"agent_run_id": agent_run_id} if agent_run_id else {}),
                **({"process": process} if process else {}),
            },
        )


async def find(s: AsyncSession, record_id: str) -> ObjectRecord | None:
    """Rekord po samym identyfikatorze, także obiektu zewnętrznego. ``None``, gdy nie istnieje."""
    obj = await external.owner_of(s, record_id)
    if obj is not None:
        from modules.objects.service import live  # lokalnie: service importuje records

        try:
            return await external.get(s, live(obj), record_id)
        except NotFound:
            return None
    rec = await s.get(ObjectRecord, record_id) if 0 < len(record_id) <= 36 else None
    return rec if rec is not None and rec.deleted_at is None else None


async def get_record(s: AsyncSession, obj: ObjectDef, record_id: str) -> ObjectRecord:
    if obj.external:
        return await external.get(s, obj, record_id)
    layer = overlay.active()
    shadow = await layer.one(s, record_id) if layer is not None else None
    rec = shadow.as_record() if shadow else await s.get(ObjectRecord, record_id)
    if rec is None or rec.object_id != obj.id or rec.deleted_at is not None:
        raise NotFound("rekord", record_id)
    return rec


async def mark_origin(s: AsyncSession, rec: ObjectRecord, label: taint.Label) -> None:
    """Dopisuje do zapisanego rekordu obce pochodzenie. Nie zmienia czasu edycji ani historii rekordu."""
    if label != taint.FOREIGN or rec.taint == taint.FOREIGN or external.is_external_id(rec.id):
        return
    await s.execute(
        update(ObjectRecord)
        .where(ObjectRecord.id == rec.id)
        .values(taint=label, updated_at=ObjectRecord.updated_at)
        .execution_options(synchronize_session=False)
    )
    set_committed_value(rec, "taint", label)


async def origin(s: AsyncSession, record_ids: list[str]) -> taint.Mark:
    """Pochodzenie danych z tych rekordów: własne dane firmy, a gdy któryś ma obce wartości, obce z nazwą obiektu."""
    names = await external.foreign_names(s, record_ids)
    for start in range(0, len(record_ids), 500):
        names.update(
            await s.scalars(
                select(ObjectDef.name)
                .join(ObjectRecord, ObjectRecord.object_id == ObjectDef.id)
                .where(
                    ObjectRecord.id.in_(record_ids[start : start + 500]),
                    ObjectRecord.taint == taint.FOREIGN,
                )
                .distinct()
            )
        )
    return taint.join(taint.OWN_DATA, *(taint.foreign("record", n) for n in sorted(names)))


async def context_text(
    s: AsyncSession,
    object_id: str,
    record_id: str,
    visible: Callable[[ObjectDef], bool] | None = None,
) -> str:
    """Rekord jako tekst dla agenta (czat, wejście procesu): nagłówek i pola z etykietami, poufne zamaskowane."""
    from modules.objects.service import get_live  # lokalnie: service importuje records

    obj = await get_live(s, object_id)
    rec = await get_record(s, obj, record_id)
    data = masked(obj, rec.data)
    key = _title_key(obj)
    title = " ".join(str((key and data.get(key)) or rec.id).split())[:120]
    refs = await labels_for(s, obj, [rec], visible)
    lines = [f"Rekord obiektu „{obj.name}”: {title} (id: {rec.id})"]
    for f in _visible(obj):
        value = data.get(f["key"])
        if value in (None, "", [], {}):
            continue
        if value != CONFIDENTIAL_MASK:
            names = {o["key"]: o["label"] for o in f.get("options") or [] if isinstance(o, dict)}
            if f["type"] == "reference":
                value = refs.get(f["key"], {}).get(str(value), value)
            elif f["type"] == "file" and isinstance(value, dict):
                value = value.get("name", "")
            elif isinstance(value, list):
                value = ", ".join(str(names.get(v, v)) for v in value)
            elif isinstance(value, bool):
                value = "tak" if value else "nie"
            else:
                value = names.get(value, value) if isinstance(value, str) else value
        lines.append(f"- {f['label']}: {str(value)[:4000]}")
    return "\n".join(lines)


async def create_record(
    s: AsyncSession,
    obj: ObjectDef,
    data: dict[str, Any],
    *,
    created_by: str,
    run_id: str | None = None,
) -> ObjectRecord:
    data = values.with_defaults(obj, data)
    if obj.external:
        clean = _validated(obj, data, None)
        await values.check(s, obj, clean, None)
        await _check_references(s, obj, clean)
        return await external.create(s, obj, clean, actor_id=created_by, run_id=run_id)
    count = await s.scalar(
        select(func.count())
        .select_from(ObjectRecord)
        .where(ObjectRecord.object_id == obj.id, ObjectRecord.deleted_at.is_(None))
    )
    if (count or 0) >= MAX_RECORDS:
        raise Conflict("objects.records_limit", f"Najwyżej {MAX_RECORDS} rekordów w obiekcie.")
    clean = _validated(obj, data, None)
    await values.check(s, obj, clean, None)
    await _check_references(s, obj, clean)
    await _resolve_files(s, obj, clean)
    await _check_unique(s, obj, clean, None)
    layer = overlay.active()
    if layer is None:
        from modules.objects import booking  # lokalnie: booking czyta rekordy tym modułem

        await booking.check(s, obj, clean, None, None)
    if layer is not None:  # bliźniak: bez bazy, blokad, audytu zapisu i wyzwalaczy
        return await overlay.save_new(s, layer, obj, new_id(), clean, created_by)
    rec = ObjectRecord(object_id=obj.id, def_version=obj.version, data={}, created_by=created_by)
    s.add(rec)
    await _persist(s, obj, rec, clean)
    await indexing.index_record(s, obj, rec)
    await locks.claim(s, obj, rec, created=True, before={})
    _audit(s, created_by, "object_record.create", rec, run_id)
    await _notify(s, RecordChange(obj.id, rec.id, "create", frozenset(clean), run_id, created_by))
    return rec


async def update_record(
    s: AsyncSession,
    obj: ObjectDef,
    record_id: str,
    data: dict[str, Any],
    *,
    actor_id: str,
    run_id: str | None = None,
) -> ObjectRecord:
    rec = await get_record(s, obj, record_id)
    if obj.external:
        clean = _validated(obj, data, rec.data)
        await values.check(s, obj, clean, dict(rec.data))
        await _check_references(s, obj, clean)
        return await external.update(s, obj, rec, clean, actor_id=actor_id, run_id=run_id)
    layer = overlay.active()
    if layer is None:
        await locks.ensure_free(s, rec.id, run_id)
    before = dict(rec.data or {})
    clean = _validated(obj, data, rec.data)
    await values.check(s, obj, clean, before)
    await _check_references(s, obj, clean)
    await _resolve_files(s, obj, clean)
    await _check_unique(s, obj, clean, rec.id)
    if layer is not None:
        return await overlay.save_change(s, layer, obj, rec, clean)
    from modules.objects import booking  # lokalnie: booking czyta rekordy tym modułem

    await booking.check(s, obj, clean, rec.id, before)
    await locks.claim(s, obj, rec, created=False, before=seal_values(obj, before, rec.id))
    rec.def_version, rec.updated_at = obj.version, utcnow()
    await _persist(s, obj, rec, clean)
    await indexing.index_record(s, obj, rec)
    _audit(s, actor_id, "object_record.update", rec, run_id)
    changed = frozenset(k for k in {*before, *clean} if before.get(k) != clean.get(k))
    if changed:
        await _notify(s, RecordChange(obj.id, rec.id, "update", changed, run_id, actor_id))
    return rec


async def _find_by_value(s: AsyncSession, obj: ObjectDef, key: str, value: Any) -> list[str]:
    """Identyfikatory rekordów z tą wartością pola: z indeksu albo z systemu obiektu zewnętrznego."""
    if not obj.external:
        return list(await indexing.find_by_value(s, obj, key, value, None))
    tree = FilterGroup(items=[Condition(field=key, op="eq", value=value)])
    rows, total = await external.query(s, obj, tree, limit=2)
    if total > 1:
        raise Conflict(
            "objects.external_ambiguous",
            f"W „{obj.name}” jest {total} rekordów z tą samą wartością pola dopasowania.",
        )
    return [r.id for r in rows]


async def upsert_record(
    s: AsyncSession,
    obj: ObjectDef,
    key_field: str,
    data: dict[str, Any],
    *,
    created_by: str,
    run_id: str | None = None,
) -> tuple[ObjectRecord, bool]:
    """Aktualizuje rekord o tej samej wartości pola unikalnego albo tworzy nowy. ``(rekord, utworzony)``."""
    field = next((f for f in _visible(obj) if f["key"] == key_field), None)
    if field is None or not (field.get("unique") or obj.external):
        raise ValidationFailed(
            "Popraw zapis do obiektu.",
            [Issue("objects.key_not_unique", f"Pole „{key_field}” nie jest unikalne.", "key")],
        )
    value = data.get(key_field)
    if value in (None, ""):
        raise ValidationFailed(
            "Popraw zapis do obiektu.",
            [
                Issue(
                    "objects.key_missing",
                    f"Brak wartości pola „{field['label']}”.",
                    f"data.{key_field}",
                )
            ],
        )
    found = await _find_by_value(s, obj, key_field, value)
    if found:
        return await update_record(
            s, obj, found[0], data, actor_id=created_by, run_id=run_id
        ), False
    return await create_record(s, obj, data, created_by=created_by, run_id=run_id), True


async def upsert_by_keys(
    s: AsyncSession,
    obj: ObjectDef,
    key_fields: list[str],
    data: dict[str, Any],
    *,
    created_by: str,
    run_id: str | None = None,
) -> tuple[ObjectRecord, bool]:
    """Szuka rekordu po kolejnych polach (np. telefon, potem e-mail): pierwszy trafiony jest aktualizowany, brak trafień
    tworzy nowy. Pola muszą być unikalne albo filtrowalne (mają indeks), a puste wartości są pomijane.
    ``(rekord, utworzony)``."""
    unique = {f["key"] for f in _visible(obj) if f.get("unique")}
    if len(key_fields) == 1 and key_fields[0] in unique:
        return await upsert_record(
            s, obj, key_fields[0], data, created_by=created_by, run_id=run_id
        )
    visible = {f["key"]: f for f in _visible(obj)}
    bad = [
        k
        for k in key_fields
        if k not in visible
        or not (visible[k].get("unique") or visible[k].get("filterable") or obj.external)
    ]
    if bad:
        raise ValidationFailed(
            "Popraw zapis do obiektu.",
            [
                Issue(
                    "objects.key_not_indexed",
                    f"Pole „{k}” nie jest unikalne ani filtrowalne.",
                    "key",
                )
                for k in bad
            ],
        )
    if not any(data.get(k) not in (None, "") for k in key_fields):
        raise ValidationFailed(
            "Popraw zapis do obiektu.",
            [Issue("objects.key_missing", "Brak wartości żadnego z pól dopasowania.", "data")],
        )
    for key in key_fields:
        value = data.get(key)
        if value in (None, ""):
            continue
        found = await _find_by_value(s, obj, key, value)
        if found:
            return await update_record(
                s, obj, found[0], data, actor_id=created_by, run_id=run_id
            ), False
    return await create_record(s, obj, data, created_by=created_by, run_id=run_id), True


async def delete_record(s: AsyncSession, obj: ObjectDef, record_id: str, *, actor_id: str) -> None:
    if obj.external:
        await external.delete(s, obj, record_id, actor_id=actor_id)
        return
    rec = await get_record(s, obj, record_id)
    layer = overlay.active()
    if layer is not None:
        await overlay.save_change(s, layer, obj, rec, dict(rec.data or {}), deleted=True)
        return
    await locks.ensure_free(s, rec.id)
    rec.deleted_at = utcnow()
    await indexing.drop_record(s, rec.id)
    await s.flush()
    _audit(s, actor_id, "object_record.delete", rec, None)


async def restore_record(
    s: AsyncSession, obj: ObjectDef, record_id: str, *, actor_id: str
) -> ObjectRecord:
    """Przywraca usunięty rekord (usunięcie tylko go oznacza). Unikalność i terminy sprawdzane jak przy zapisie."""
    rec = await s.get(ObjectRecord, record_id)
    if rec is None or rec.object_id != obj.id or rec.deleted_at is None:
        raise NotFound("rekord", record_id)
    await locks.ensure_free(s, rec.id)
    data = dict(rec.data or {})
    await _check_unique(s, obj, data, rec.id)
    from modules.objects import booking  # lokalnie: booking czyta rekordy tym modułem

    await booking.check(s, obj, data, rec.id, None)
    rec.deleted_at = None
    await s.flush()
    await indexing.index_record(s, obj, rec)
    _audit(s, actor_id, "object_record.restore", rec, None)
    return rec


def as_tree(filters: list[Filter] | FilterGroup | None) -> FilterGroup:
    """Filtry jako drzewo (dawna lista z ``group`` też), bez warunków bez pola."""
    if filters is None:
        return FilterGroup()
    tree = (
        filters
        if isinstance(filters, FilterGroup)
        else FilterGroup.model_validate([f.model_dump() for f in filters])
    )
    return filter_expr.map_conditions(tree, lambda c: c if c.field else None)


def _sql(obj: ObjectDef, item: Condition | FilterGroup) -> ColumnElement[bool] | None:
    """Warunek SQL dla warunku albo całej grupy, ``None``, gdy choć jeden warunek nie ma indeksu."""
    if isinstance(item, Condition):
        return indexing.clause_for(obj, item.field, item.op, item.value)
    parts = [_sql(obj, i) for i in item.items]
    if not parts or any(p is None for p in parts):
        return None
    found = [p for p in parts if p is not None]
    if len(found) == 1:
        return found[0]
    return and_(*found) if item.op == "and" else or_(*found)


def matches(tree: FilterGroup, data: dict[str, Any]) -> bool:
    """Czy dane jednego rekordu spełniają filtr (pusty filtr: zawsze). Te same reguły co lista rekordów."""
    return _holds(tree, data)


def _holds(item: Condition | FilterGroup, data: dict[str, Any]) -> bool:
    if isinstance(item, Condition):
        return _match(data.get(item.field), item)
    return filter_expr.evaluate(item, lambda c: _match(data.get(c.field), c))


def _match(value: Any, f: Filter | Condition) -> bool:
    if f.op == "contains":
        needle = str(f.value or "").lower()
        if isinstance(value, list):
            return any(needle in str(v).lower() for v in value)
        return needle in str(value if value is not None else "").lower()
    if value is None:
        return f.op == "ne" and f.value is not None
    if isinstance(value, list):
        return (
            (f.value in value)
            if f.op == "eq"
            else (f.value not in value)
            if f.op == "ne"
            else False
        )
    left, right = value, f.value
    if isinstance(value, bool) or f.op in ("eq", "ne"):
        eq = _norm(left) == _norm(right) or str(left).lower() == str(right).lower()
        return eq if f.op == "eq" else not eq
    try:
        if isinstance(left, int | float):
            right = float(right)
        a, b = left, right
    except (TypeError, ValueError):
        return False
    return bool({"gt": a > b, "gte": a >= b, "lt": a < b, "lte": a <= b}[f.op])


def _sort_key(value: Any) -> tuple[int, Any]:
    if value is None:
        return (1, 0)
    if isinstance(value, list):
        return (0, ",".join(str(v) for v in value))
    return (0, value.lower() if isinstance(value, str) else value)


def _sql_order(obj: ObjectDef, sort: str | None, desc: bool) -> list[Any] | None:
    """Sortowanie w SQL (rekordy bez wartości na końcu). ``None``, gdy pole wymaga sortowania w Pythonie."""
    if sort in (None, "created_at", "updated_at"):
        col = ObjectRecord.updated_at if sort == "updated_at" else ObjectRecord.created_at
        newest_first = desc or sort is None
        return [col.desc() if newest_first else col.asc(), ObjectRecord.id]
    spec = next((f for f in _visible(obj) if f["key"] == sort), None)
    if spec is None or spec["type"] not in ("text", "textarea", "number", "date", "choice"):
        return None
    node = ObjectRecord.data[sort]
    expr: Any = node.as_float() if spec["type"] == "number" else ulower(node.as_string())
    return [expr.is_(None), expr.desc() if desc else expr.asc(), ObjectRecord.id]


async def query_records(
    s: AsyncSession,
    obj: ObjectDef,
    *,
    filters: list[Filter] | FilterGroup | None = None,
    sort: str | None = None,
    desc: bool = False,
    limit: int = 50,
    offset: int = 0,
    updated_after: datetime | None = None,
) -> tuple[list[ObjectRecord], int]:
    keys = {f["key"] for f in _visible(obj)}
    tree = as_tree(filters)
    bad = [c.field for c in filter_expr.conditions(tree) if c.field not in keys]
    if bad or (sort and sort not in keys and sort not in ("created_at", "updated_at")):
        raise ValidationFailed(
            "Popraw filtr.",
            [
                Issue("objects.unknown_field", f"Nieznane pole „{k}”.", "filters")
                for k in [*bad, *([sort] if sort and sort not in keys else [])]
            ],
        )
    if obj.external:
        if updated_after is not None:
            raise ValidationFailed(
                "Popraw filtr.",
                [
                    Issue(
                        "objects.external_updated",
                        "Obiekt zewnętrzny nie ma czasu zmiany rekordu. Filtruj po jego polu z datą.",
                        "updated_after",
                    )
                ],
            )
        return await external.query(s, obj, tree, sort=sort, desc=desc, limit=limit, offset=offset)
    # warunki na polach z indeksem robi SQL na indeksie, na pozostałych SQL na kolumnie JSON (``scan``). Python
    # dopasowuje tylko to, czego baza nie policzy tak samo (np. pole poufne). Składnik głównej grupy I idzie do
    # SQL tylko w całości
    clauses: list[ColumnElement[bool]] = []
    rest: list[Condition | FilterGroup] = []
    dialect = s.get_bind().dialect.name
    for item in list(tree.items) if tree.op == "and" else [tree] if tree.items else []:
        clause = _sql(obj, item)
        if clause is None:
            clause = scan.clause(obj, item, dialect)
        if clause is None:
            rest.append(item)
        else:
            clauses.append(clause)
    where = (ObjectRecord.object_id == obj.id, ObjectRecord.deleted_at.is_(None), *clauses)
    if updated_after is not None:
        where = (*where, ObjectRecord.updated_at > updated_after)
    layer = overlay.active()
    shadows = await layer.all(s, obj.id) if layer is not None else {}
    if shadows:  # rekordy zmienione w próbie zastępują te z bazy i przechodzą przez te same warunki
        where = (*where, ObjectRecord.id.not_in(list(shadows)))
        tops = list(tree.items) if tree.op == "and" else [tree] if tree.items else []
        changed = [
            v.as_record()
            for v in shadows.values()
            if not v.deleted and all(_shadow_holds(obj, item, v.data) for item in tops)
        ]
        return await _merged(s, where, rest, changed, sort, desc, limit, offset)
    if not rest:
        order = _sql_order(obj, sort, desc)
        if order is not None:
            total = await s.scalar(select(func.count()).select_from(ObjectRecord).where(*where))
            page = await s.scalars(
                select(ObjectRecord).where(*where).order_by(*order).limit(limit).offset(offset)
            )
            return list(page), int(total or 0)
    stmt = (
        select(ObjectRecord)
        .where(*where)
        .order_by(ObjectRecord.created_at, ObjectRecord.id)
        .limit(MAX_SCAN)
    )
    rows = [r for r in await s.scalars(stmt) if all(_holds(item, r.data) for item in rest)]
    rows = _sorted(rows, sort, desc)
    return rows[offset : offset + limit], len(rows)


def _shadow_holds(obj: ObjectDef, item: Condition | FilterGroup, data: dict[str, Any]) -> bool:
    """Warunek na rekordzie z warstwy bliźniaka: jak w indeksie, gdy dla rekordów z bazy liczy go SQL."""
    if _sql(obj, item) is None:
        return _holds(item, data)

    def leaf(c: Condition) -> bool:
        return indexing.holds(obj, c.field, c.op, c.value, data.get(c.field))

    return leaf(item) if isinstance(item, Condition) else filter_expr.evaluate(item, leaf)


async def _merged(
    s: AsyncSession,
    where: tuple[ColumnElement[bool], ...],
    rest: list[Condition | FilterGroup],
    changed: list[ObjectRecord],
    sort: str | None,
    desc: bool,
    limit: int,
    offset: int,
) -> tuple[list[ObjectRecord], int]:
    """Strona wyników w bliźniaku: rekordy z bazy bez zmienionych w próbie i zmienione razem. Domyślna kolejność
    bez warunków spoza indeksu bierze z bazy tylko potrzebny początek, inaczej przegląd jak poza bliźniakiem."""
    base = select(ObjectRecord).where(*where)
    if not rest and sort is None:
        total = await s.scalar(select(func.count()).select_from(ObjectRecord).where(*where))
        page = await s.scalars(
            base.order_by(ObjectRecord.created_at.desc(), ObjectRecord.id).limit(offset + limit)
        )
        rows = _sorted([*page, *changed], None, False)
        return rows[offset : offset + limit], int(total or 0) + len(changed)
    scan = base.order_by(ObjectRecord.created_at, ObjectRecord.id).limit(MAX_SCAN)
    rows = [r for r in await s.scalars(scan) if all(_holds(item, r.data) for item in rest)]
    rows = _sorted([*rows, *changed], sort, desc)
    return rows[offset : offset + limit], len(rows)


def _sorted(rows: list[ObjectRecord], sort: str | None, desc: bool) -> list[ObjectRecord]:
    rows = sorted(rows, key=lambda r: r.id) if world.current() else rows
    if sort in ("created_at", "updated_at"):
        rows.sort(key=lambda r: getattr(r, str(sort)), reverse=desc)
    elif sort:
        # rekordy bez wartości zawsze na końcu, niezależnie od kierunku
        have = sorted(
            (r for r in rows if r.data.get(sort) is not None),
            key=lambda r: _sort_key(r.data.get(sort)),
            reverse=desc,
        )
        rows = have + [r for r in rows if r.data.get(sort) is None]
    else:
        rows.sort(key=lambda r: r.created_at, reverse=True)
    return rows


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "tak" if value else "nie"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    if isinstance(value, dict) and "content_type" in value:  # pole „Plik”: nazwa zamiast opisu
        value = value.get("name", "")
    return formula_safe(str(value))


#: początki komórki, które arkusz czyta jako formułę (także po spacjach, tabulatorze i końcu wiersza)
_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def formula_safe(text: str) -> str:
    """Ochrona przed wstrzyknięciem formuł w arkuszu (OWASP CSV Injection)."""
    return "'" + text if text.lstrip(" ")[:1] in _FORMULA or text[:1] in _FORMULA else text


async def export_csv(
    s: AsyncSession,
    obj: ObjectDef,
    filters: list[Filter] | FilterGroup | None = None,
    columns: list[str] | None = None,
) -> tuple[str, bool]:
    """CSV (z BOM dla Excela). Drugi element: ``True``, gdy wynik obcięto do ``MAX_EXPORT`` wierszy."""
    rows, total = await query_records(s, obj, filters=filters, limit=MAX_EXPORT)
    fields = _visible(obj)
    if columns is not None:
        by_key = {f["key"]: f for f in fields}
        fields = [by_key[k] for k in columns if k in by_key]
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow([formula_safe(str(f["label"])) for f in fields])
    for r in rows:
        w.writerow([_cell(r.data.get(f["key"])) for f in fields])
    return "﻿" + out.getvalue(), total > len(rows)

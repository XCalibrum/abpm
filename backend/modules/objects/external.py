# SPDX-License-Identifier: LicenseRef-ABPM
"""Obiekty zewnętrzne: rekordy leżą w systemie usługi z łącznikiem (np. w tabeli bazy), a XBPM czyta je i zapisuje
na żywo, bez kopii i bez AI.

``records.py`` kieruje tu każdy odczyt i zapis obiektu z ``external``, więc strony, procesy, formularze i narzędzia
agentów działają tak samo jak na zwykłych obiektach. Rekord to ``ObjectRecord`` poza sesją, a jego id koduje wartości
klucza wiersza (``ext_<początek id obiektu>_<klucz>``).

Zasady: warunki, sortowanie, stronicowanie i liczenie robi system źródłowy, wartości są zawsze wiązane. Domyślnie tylko
odczyt, a dodawanie, zmianę i usuwanie włącza się osobno dla obiektu. Obiekt działa z poświadczeniem usługi, więc jego
właściciel musi móc tę usługę edytować (sprawdzane przy zapisie i przy każdym użyciu). Zapis w systemie jest od razu
trwały: nie cofa go błąd dalszej części kroku, nie ma blokad rekordów, kosza ani wyzwalaczy rekordów. Zmiany
rekordów śledzi za to pole daty zmiany (``changed_field``): zakłada usługę wyzwalającą „Rekord zewnętrzny” (A19).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
from collections.abc import Iterable
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import filter_expr, taint
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.filter_expr import Condition, FilterGroup
from modules import audit, forms, services
from modules.identity import Principal
from modules.identity import access as rights
from modules.objects import access, locks
from modules.objects.models import ObjectDef, ObjectRecord
from modules.objects.spec import MAX_FIELDS, External, ObjectField

#: brama usług, wpinana w ``app/wiring.py``
GATEWAY: services.ServiceGateway | None = None

PREFIX = "ext_"
MAX_ID = 200
#: najwięcej wierszy jednego odczytu (eksport, oś czasu)
MAX_ROWS = 10_000
#: krócej niż czekanie SQLite na blokadę (30 s), bo odczyt bywa w środku transakcji przebiegu
MAX_TIMEOUT = 20.0
MAX_GROUPS = 10_000
FIELD_TYPES = frozenset({"text", "textarea", "number", "date", "boolean", "choice", "reference"})
#: typ kolumny systemu → typ pola obiektu
SUGGESTED = {
    "integer": "number",
    "number": "number",
    "boolean": "boolean",
    "date": "date",
    "datetime": "date",
    "json": "textarea",
}


# ---------------------------------------------------------------- definicja


def of(obj: ObjectDef) -> External | None:
    return External.model_validate(obj.external) if obj.external else None


def _column(f: dict[str, Any]) -> str:
    return str(f.get("column") or f["key"])


def _fields(obj: ObjectDef) -> dict[str, dict[str, Any]]:
    return {str(f["key"]): f for f in obj.fields if not f.get("hidden")}


async def _service(s: AsyncSession, service_id: str) -> services.Service:
    try:
        return await services.get(s, service_id)
    except NotFound:
        raise DomainError(
            "objects.external_service",
            "Usługa, z której korzysta ten obiekt zewnętrzny, już nie istnieje.",
            status_code=409,
        ) from None


async def _connection(
    s: AsyncSession, ext: External, run_id: str | None = None
) -> tuple[Any, services.connectors.Connection]:
    assert GATEWAY is not None, "Brama usług nie jest wpięta"
    svc = await _service(s, ext.service_id)
    connector, conn = await GATEWAY.connection(svc, ext.environment, run_id, audit_in=s)
    conn.timeout = min(conn.timeout, MAX_TIMEOUT)
    return connector, conn


def _source(ext: External) -> dict[str, Any]:
    return {"query": ext.query} if ext.source == "query" else {"resource": ext.resource}


async def ensure_service(s: AsyncSession, actor: Principal, ext: External) -> None:
    svc = await s.get(services.Service, ext.service_id)
    if svc is None or not rights.can_edit(actor, svc.owner_id):
        message = "Wybierz usługę, którą możesz edytować. Obiekt korzysta z jej poświadczenia."
        raise ValidationFailed(
            message, [Issue("objects.external_service", message, "external.service_id")]
        )


async def _ensure_owner(s: AsyncSession, obj: ObjectDef, ext: External) -> None:
    """Właściciel obiektu, który stracił prawo do usługi, nie daje już innym dostępu do jej danych."""
    svc = await _service(s, ext.service_id)
    if svc.owner_id == obj.owner_id:
        return
    owner = await access.principal(s, obj.owner_id)
    if owner is None or not rights.can_edit(owner, svc.owner_id):
        raise DomainError(
            "objects.external_owner",
            f"Właściciel obiektu „{obj.name}” nie ma już prawa do usługi „{svc.name}”.",
            status_code=403,
        )


async def _open(
    s: AsyncSession, obj: ObjectDef, run_id: str | None = None
) -> tuple[External, Any, services.connectors.Connection]:
    ext = of(obj)
    assert ext is not None
    await _ensure_owner(s, obj, ext)
    connector, conn = await _connection(s, ext, run_id)
    return ext, connector, conn


async def columns_of(
    s: AsyncSession, actor: Principal, ext: External
) -> tuple[list[dict[str, Any]], list[str]]:
    columns, key, _writes = await source_of(s, actor, ext)
    return columns, key


async def source_of(
    s: AsyncSession, actor: Principal, ext: External
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Kolumny źródła, proponowany klucz (dla zapytania: z pierwszych wierszy, bez klucza) i możliwe zapisy."""
    await ensure_service(s, actor, ext)
    connector, conn = await _connection(s, ext)
    if ext.source == "table":
        found = await services.connectors.describe(connector, conn, ext.resource)
        return found["columns"], found["key"], found["writes"]
    problem = _query_problem(services.connectors.check(connector, ext.query))
    if problem:
        raise ValidationFailed(
            problem, [Issue("objects.external_query", problem, "external.query")]
        )
    result = await services.connectors.run_text(
        connector, conn, ext.query, {}, max_rows=50, read_only=True
    )
    return (
        [
            {**c, "type": _guess(c, [r.get(c["name"]) for r in result["rows"]]), "nullable": True}
            for c in result["columns"]
        ],
        [],
        [],
    )


def _query_problem(found: dict[str, Any]) -> str | None:
    if not found["ok"]:
        return str(found["problems"][0]["message"])
    if not found["read_only"]:
        return "Źródłem obiektu może być tylko zapytanie, które czyta dane."
    return "Zapytanie obiektu nie może mieć parametrów." if found["params"] else None


def _guess(column: dict[str, Any], values: list[Any]) -> str:
    """Typ kolumny zapytania, gdy sterownik go nie podaje: z wartości."""
    if column.get("type") in SUGGESTED:
        return str(column["type"])
    seen = [v for v in values if v is not None]
    if seen and all(isinstance(v, bool) for v in seen):
        return "boolean"
    if seen and all(isinstance(v, int | float) and not isinstance(v, bool) for v in seen):
        return "number"
    if seen and all(isinstance(v, dict | list) for v in seen):
        return "json"
    if seen and all(isinstance(v, str) for v in seen):
        for kind in ("date", "datetime"):
            if all(len(v) >= 10 and forms.parse_date_value(kind, v) is not None for v in seen):
                return kind
    return "text"


def suggest(columns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pola obiektu z kolumn: stały klucz z nazwy, etykieta po ludzku, typ zgodny z kolumną."""
    out: list[dict[str, Any]] = []
    used: set[str] = set()
    for c in columns[:MAX_FIELDS]:
        name = str(c["name"])
        base, n = forms.slugify(name, "pole")[:36], 2
        key = base
        while key in used:
            key, n = f"{base}_{n}", n + 1
        used.add(key)
        field: dict[str, Any] = {
            "key": key,
            "label": services.humanize(name),
            "column": name,
            "type": SUGGESTED.get(str(c.get("type")), "text"),
        }
        if c.get("type") == "datetime":
            field["date_format"] = "datetime"
        out.append(field)
    return out


def check_fields(ext: External, fields: list[ObjectField]) -> None:
    """Czego pole obiektu zewnętrznego nie umie: unikalność i indeks należą do systemu źródłowego."""
    issues: list[Issue] = []
    for i, f in enumerate(fields):
        if f.type not in FIELD_TYPES:
            issues.append(
                Issue(
                    "objects.external_type",
                    f"Pole „{f.label}”: obiekt zewnętrzny nie ma pól wielokrotnego wyboru ani plików.",
                    f"fields.{i}.type",
                )
            )
        f.unique = f.filterable = False
    if ext.changed_field:
        kinds = {f.key: f.type for f in fields if not f.hidden}
        if kinds.get(ext.changed_field) != "date":
            issues.append(
                Issue(
                    "objects.external_changed",
                    "Wyzwalacz potrzebuje pola z datą zmiany rekordu. Wybierz pole typu data.",
                    "external.changed_field",
                )
            )
    writes = ext.allow_create or ext.allow_update or ext.allow_delete
    if writes and ext.source == "query":
        issues.append(
            Issue(
                "objects.external_write",
                "Obiekt z zapytania tylko czyta. Do zapisu wybierz tabelę.",
                "external.source",
            )
        )
    if issues:
        raise ValidationFailed(issues[0].message, issues)


async def verify(
    s: AsyncSession, actor: Principal, ext: External, fields: list[dict[str, Any]]
) -> None:
    """Kolumny pól i klucza istnieją w źródle (pyta system)."""
    columns, _key, writes = await source_of(s, actor, ext)
    if refused := [
        what
        for on, kind, what in (
            (ext.allow_create, "insert", "dodawania"),
            (ext.allow_update, "update", "zmiany"),
            (ext.allow_delete, "delete", "usuwania"),
        )
        if on and kind not in writes
    ]:
        message = f"Ten system nie ma {' ani '.join(refused)} rekordów."
        raise ValidationFailed(
            message, [Issue("objects.external_write", message, "external.source")]
        )
    names = {c["name"] for c in columns}
    missing = [
        Issue("objects.external_column", f"Brak kolumny „{k}” w źródle.", "external.key")
        for k in ext.key
        if k not in names
    ] + [
        Issue(
            "objects.external_column",
            f"Pole „{f['label']}”: brak kolumny „{_column(f)}” w źródle.",
            f"fields.{i}.column",
        )
        for i, f in enumerate(fields)
        if not f.get("hidden") and _column(f) not in names
    ]
    if missing and names:
        raise ValidationFailed(missing[0].message, missing)


# ---------------------------------------------------------------- identyfikator rekordu


def is_external_id(record_id: str) -> bool:
    return record_id.startswith(PREFIX)


def _mark(object_id: str) -> str:
    return f"{PREFIX}{object_id[:8]}_"


def encode(object_id: str, key: list[Any]) -> str:
    raw = json.dumps(key, ensure_ascii=False, separators=(",", ":")).encode()
    out = _mark(object_id) + base64.urlsafe_b64encode(raw).decode().rstrip("=")
    if len(out) > MAX_ID:
        raise DomainError(
            "objects.external_key", "Klucz wiersza jest za długi. Wybierz krótszy klucz obiektu."
        )
    return out


def decode(obj: ObjectDef, ext: External, record_id: str) -> dict[str, Any]:
    """Kolumny klucza z wartościami. Obcy albo uszkodzony identyfikator to nieistniejący rekord."""
    mark = _mark(obj.id)
    if record_id.startswith(mark) and len(record_id) <= MAX_ID:
        text = record_id[len(mark) :]
        try:
            values = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
        except (binascii.Error, ValueError):
            values = None
        if isinstance(values, list) and len(values) == len(ext.key):
            return dict(zip(ext.key, values, strict=True))
    raise NotFound("rekord", record_id)


def audit_id(record_id: str) -> str:
    """Cel wpisu audytu ma 80 znaków, dłuższy klucz zastępuje jego skrót."""
    if len(record_id) <= 80:
        return record_id
    return f"{record_id[:13]}{hashlib.sha256(record_id.encode()).hexdigest()}"


async def owner_of(s: AsyncSession, record_id: str) -> ObjectDef | None:
    """Obiekt zewnętrzny, do którego należy identyfikator."""
    if not is_external_id(record_id):
        return None
    head = record_id[len(PREFIX) : len(PREFIX) + 8]
    rows = await s.scalars(select(ObjectDef).where(ObjectDef.id.startswith(head, autoescape=True)))
    return next((o for o in rows if o.external), None)


async def foreign_names(s: AsyncSession, record_ids: Iterable[str]) -> set[str]:
    """Nazwy obiektów, których usługa jest oznaczona „Dane z zewnątrz”."""
    heads = {i[: len(PREFIX) + 8]: i for i in record_ids if is_external_id(i)}
    out: set[str] = set()
    for record_id in heads.values():
        obj = await owner_of(s, record_id)
        if obj is not None and await _is_foreign(s, obj):
            out.add(obj.name)
    return out


async def _is_foreign(s: AsyncSession, obj: ObjectDef) -> bool:
    ext = of(obj)
    svc = await s.get(services.Service, ext.service_id) if ext else None
    return svc is not None and services.response_mark(svc).label == taint.FOREIGN


# ---------------------------------------------------------------- wartości


async def _ref_targets(s: AsyncSession, obj: ObjectDef) -> dict[str, ObjectDef]:
    """Pola odwołań do obiektów zewnętrznych z jednym kluczem: w tabeli leży wartość klucza, w XBPM id rekordu."""
    out: dict[str, ObjectDef] = {}
    for key, f in _fields(obj).items():
        if f["type"] != "reference":
            continue
        target = await s.get(ObjectDef, str(f.get("ref_object") or ""))
        ext = of(target) if target is not None else None
        if target is not None and ext is not None and len(ext.key) == 1:
            out[key] = target
    return out


def _read(f: dict[str, Any], value: Any, target: ObjectDef | None) -> Any:
    """Wartość z systemu jako wartość pola obiektu."""
    if value is None:
        return None
    kind = f["type"]
    if kind == "reference":
        return encode(target.id, [value]) if target is not None else str(value)
    if kind == "boolean":
        if isinstance(value, str):
            return value.strip().lower() in ("1", "t", "true", "y", "yes", "tak")
        return bool(value)
    if kind == "number":
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int | float):
            return int(value) if value == int(value) and abs(value) < 2**53 else value
        try:
            return float(str(value).replace(",", "."))
        except ValueError:
            return None
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if kind == "date":
        return _read_date(str(f.get("date_format") or "date"), text)
    return text


def _read_date(fmt: str, text: str) -> str:
    text = text.strip().replace(" ", "T", 1)
    if fmt == "date":
        return text[:10]
    if fmt == "time":
        return (text.split("T", 1)[-1])[:5]
    return text[:16] if len(text) > 10 else f"{text[:10]}T00:00"


def _bound(f: dict[str, Any], value: Any, target: ObjectDef | None) -> Any:
    """Wartość pola jako wartość dla systemu: liczby, daty i tak/nie w swoich typach. ``ValueError``, gdy nie pasuje."""
    if value is None or value == "":
        return None
    kind = f["type"]
    if kind == "reference" and target is not None:
        ext = of(target)
        assert ext is not None
        try:
            return next(iter(decode(target, ext, str(value)).values()))
        except NotFound:
            return str(value)
    if kind == "number":
        if isinstance(value, int | float):
            return value
        number = float(str(value).replace(",", "."))
        return int(number) if number == int(number) else number
    if kind == "boolean":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "tak", "1"):
            return True
        if text in ("false", "nie", "0"):
            return False
        raise ValueError(value)
    if kind == "date":
        fmt = str(f.get("date_format") or "date")
        text = str(value)
        if fmt == "date":
            return date.fromisoformat(text[:10])
        if fmt == "time":
            return time.fromisoformat(text)
        return datetime.fromisoformat(text)
    return str(value)


NEVER: dict[str, Any] = {"op": "never"}


async def _where(s: AsyncSession, obj: ObjectDef, tree: FilterGroup) -> dict[str, Any] | None:
    """Filtr XBPM jako drzewo warunków na kolumnach, niezależne od języka systemu."""
    fields, targets = _fields(obj), await _ref_targets(s, obj)

    def leaf(c: Condition) -> dict[str, Any]:
        f = fields[c.field]
        column = {"column": _column(f), "type": f["type"]}
        if c.value in (None, "") and c.op != "contains":
            return {**column, "op": "null" if c.op == "eq" else "not_null"}
        if c.op == "contains":
            return {**column, "op": "contains", "value": str(c.value or "")}
        try:
            value = _bound(f, c.value, targets.get(c.field))
        except ValueError:
            # wartość innego typu niż pole: nic nie jest jej równe
            return {"op": "not_null", **column} if c.op == "ne" else NEVER
        return {**column, "op": c.op, "value": value}

    def walk(g: FilterGroup) -> dict[str, Any]:
        return {
            "op": g.op,
            "items": [walk(i) if isinstance(i, FilterGroup) else leaf(i) for i in g.items],
        }

    return None if tree.empty else walk(tree)


def _record(
    obj: ObjectDef,
    ext: External,
    row: dict[str, Any],
    targets: dict[str, ObjectDef],
    label: str | None,
) -> ObjectRecord:
    """Wiersz jako rekord poza sesją (nie ma go w bazie XBPM). Daty utworzenia i zmiany są datami definicji."""
    data = {
        k: v
        for k, f in _fields(obj).items()
        if (v := _read(f, row.get(_column(f)), targets.get(k))) is not None
    }
    return ObjectRecord(
        id=encode(obj.id, [row.get(k) for k in ext.key]),
        object_id=obj.id,
        def_version=obj.version,
        data=data,
        created_by="external",
        created_at=obj.created_at,
        updated_at=obj.updated_at,
        taint=label,
    )


# ---------------------------------------------------------------- odczyt


async def _label(s: AsyncSession, obj: ObjectDef) -> str | None:
    return taint.FOREIGN if await _is_foreign(s, obj) else None


async def changed_since(
    s: AsyncSession, obj: ObjectDef, mark: str | None, limit: int
) -> list[ObjectRecord]:
    """Rekordy zmienione od ``mark`` (włącznie), od najstarszej zmiany, według pola daty zmiany obiektu. ``None``: jeden
    rekord z najnowszą zmianą (od niego wyzwalacz zaczyna), pusty tekst: wszystkie. Rekordy bez daty zmiany się nie
    liczą."""
    ext = of(obj)
    if ext is None or not ext.changed_field:
        raise Conflict("objects.external_unwatched", "Obiekt nie ma pola daty zmiany rekordu.")
    key = ext.changed_field
    if mark is None:
        tree = FilterGroup(items=[Condition(field=key, op="ne", value=None)])
        rows, _ = await query(s, obj, tree, sort=key, desc=True, limit=1)
        return rows
    # pusty znacznik: system nie miał jeszcze żadnej daty zmiany, więc liczy się każda
    tree = FilterGroup(
        items=[
            Condition(field=key, op="gte", value=mark)
            if mark
            else Condition(field=key, op="ne", value=None)
        ]
    )
    rows, _ = await query(s, obj, tree, sort=key, desc=False, limit=limit)
    return rows


def _columns(obj: ObjectDef, ext: External) -> list[str]:
    return list(dict.fromkeys([*ext.key, *(_column(f) for f in _fields(obj).values())]))


async def query(
    s: AsyncSession,
    obj: ObjectDef,
    tree: FilterGroup,
    *,
    sort: str | None = None,
    desc: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ObjectRecord], int]:
    """Strona rekordów i ich liczba. Bez wskazanego pola kolejność wyznacza klucz, od najwyższego."""
    where = await _where(s, obj, tree)
    ext, connector, conn = await _open(s, obj)
    fields = _fields(obj)
    order = [(k, True) for k in ext.key]
    if sort in fields:
        order = [(_column(fields[sort]), desc), *((k, False) for k in ext.key)]
    # nikt nie wybrał kolejności, więc system bez sortowania może oddać stronę w swojej
    conn.extra["any_order"] = sort not in fields
    rows, total = await services.connectors.select_rows(
        connector,
        conn,
        _source(ext),
        columns=_columns(obj, ext),
        where=where,
        order=[x for i, x in enumerate(order) if x[0] not in {o[0] for o in order[:i]}],
        limit=min(limit, MAX_ROWS),
        offset=offset,
    )
    targets, label = await _ref_targets(s, obj), await _label(s, obj)
    return [_record(obj, ext, r, targets, label) for r in rows], total


async def _by_key(
    s: AsyncSession,
    obj: ObjectDef,
    ext: External,
    connector: Any,
    conn: services.connectors.Connection,
    key: dict[str, Any],
) -> ObjectRecord | None:
    where = {
        "op": "and",
        "items": [{"column": k, "type": "key", "op": "eq", "value": v} for k, v in key.items()],
    }
    rows, _ = await services.connectors.select_rows(
        connector,
        conn,
        _source(ext),
        columns=_columns(obj, ext),
        where=where,
        order=[(k, False) for k in ext.key],
        limit=1,
        offset=0,
    )
    if not rows:
        return None
    return _record(obj, ext, rows[0], await _ref_targets(s, obj), await _label(s, obj))


async def get(s: AsyncSession, obj: ObjectDef, record_id: str) -> ObjectRecord:
    ext = of(obj)
    assert ext is not None
    key = decode(obj, ext, record_id)
    ext, connector, conn = await _open(s, obj)
    found = await _by_key(s, obj, ext, connector, conn, key)
    if found is None:
        raise NotFound("rekord", record_id)
    return found


async def by_ids(s: AsyncSession, obj: ObjectDef, ids: Iterable[str]) -> dict[str, ObjectRecord]:
    """Rekordy o tych identyfikatorach jednym zapytaniem (np. nazwy odwołań). Brakujące są pomijane."""
    ext = of(obj)
    assert ext is not None
    keys = []
    for record_id in ids:
        try:
            keys.append(decode(obj, ext, record_id))
        except NotFound:
            continue
    if not keys:
        return {}
    ext, connector, conn = await _open(s, obj)
    where = {
        "op": "or",
        "items": [
            {
                "op": "and",
                "items": [
                    {"column": k, "type": "key", "op": "eq", "value": v} for k, v in key.items()
                ],
            }
            for key in keys[:MAX_ROWS]
        ],
    }
    rows, _ = await services.connectors.select_rows(
        connector,
        conn,
        _source(ext),
        columns=_columns(obj, ext),
        where=where,
        order=[(k, False) for k in ext.key],
        limit=len(keys),
        offset=0,
    )
    targets, label = await _ref_targets(s, obj), await _label(s, obj)
    found = [_record(obj, ext, r, targets, label) for r in rows]
    return {r.id: r for r in found}


async def search_text(s: AsyncSession, obj: ObjectDef, text: str, limit: int) -> list[ObjectRecord]:
    """Rekordy, których dowolne niepoufne pole tekstowe zawiera tekst (szukanie agenta)."""
    keys = [
        k
        for k, f in _fields(obj).items()
        if f["type"] in ("text", "textarea", "choice") and not f.get("confidential")
    ]
    if not keys:
        return []
    tree = FilterGroup(
        op="or",
        items=[
            Condition(field=k, op="contains", value=text)
            for k in keys[: filter_expr.MAX_CONDITIONS]
        ],
    )
    rows, _ = await query(s, obj, tree, limit=limit)
    return rows


async def aggregate(
    s: AsyncSession,
    obj: ObjectDef,
    tree: FilterGroup,
    *,
    groups: list[tuple[str, bool]],
    field: str = "",
) -> list[dict[str, Any]]:
    """Liczenie po stronie systemu. ``groups``: ``(klucz pola, czy daty zebrać po dniu)``. Wiersz wyniku:
    ``{"groups": [..], "rows": n, "count": n, "sum", "min", "max"}`` (ostatnie cztery dla pola liczbowego ``field``)."""
    where = await _where(s, obj, tree)
    ext, connector, conn = await _open(s, obj)
    fields, targets = _fields(obj), await _ref_targets(s, obj)
    measured = fields.get(field)
    numeric = measured is not None and measured["type"] == "number"
    rows = await services.connectors.aggregate_rows(
        connector,
        conn,
        _source(ext),
        groups=[
            {
                "column": _column(fields[k]),
                "type": fields[k]["type"],
                "by_day": by_day and fields[k]["type"] == "date",
            }
            for k, by_day in groups
        ],
        column=_column(measured) if measured is not None and numeric else None,
        where=where,
        limit=MAX_GROUPS,
    )
    out = []
    for r in rows:
        values = []
        for (k, by_day), raw in zip(groups, r["groups"], strict=True):
            f = fields[k]
            day = by_day and f["type"] == "date" and raw is not None
            values.append(str(raw)[:10] if day else _read(f, raw, targets.get(k)))
        out.append({**r, "groups": values})
    return out


# ---------------------------------------------------------------- zapis


def _refuse(obj: ObjectDef, allowed: bool, what: str) -> None:
    writer = locks.current_writer()
    if writer is not None and writer.scope is not None:
        raise Conflict(
            "objects.external_scope",
            f"„{obj.name}” to obiekt zewnętrzny. W kroku „Rozdziel” z wycofywaniem nie można do niego zapisywać, "
            "bo zapisu w innym systemie nie da się cofnąć.",
        )
    if not allowed:
        raise DomainError(
            "objects.external_readonly",
            f"Obiekt zewnętrzny „{obj.name}” nie pozwala na {what}. Zmienia to jego właściciel w ustawieniach źródła.",
            status_code=403,
        )


async def _values(
    s: AsyncSession, obj: ObjectDef, data: dict[str, Any], keys: Iterable[str]
) -> dict[str, Any]:
    fields, targets = _fields(obj), await _ref_targets(s, obj)
    return {
        _column(fields[k]): _bound(fields[k], data.get(k), targets.get(k))
        for k in keys
        if k in fields
    }


async def create(
    s: AsyncSession, obj: ObjectDef, clean: dict[str, Any], *, actor_id: str, run_id: str | None
) -> ObjectRecord:
    ext, connector, conn = await _open(s, obj, run_id)
    _refuse(obj, ext.allow_create, "dodawanie rekordów")
    # puste pola pomijamy: system nada wartości domyślne i kolejny numer klucza
    given = [k for k, v in clean.items() if v not in (None, "")]
    values = await _values(s, obj, clean, given)
    key = await services.connectors.write_row(
        connector, conn, "insert", ext.resource, key=dict.fromkeys(ext.key), values=values
    )
    if any(key.get(k) is None for k in ext.key):
        raise DomainError(
            "objects.external_key",
            f"Rekord zapisano w „{obj.name}”, ale system nie podał jego klucza. Dodaj pole z kluczem do obiektu.",
        )
    _audit(
        s, actor_id, "object_record.create", obj, encode(obj.id, [key[k] for k in ext.key]), run_id
    )
    found = await _by_key(s, obj, ext, connector, conn, {k: key[k] for k in ext.key})
    if found is None:  # np. widok bezpieczeństwa wierszy ukrywa nowy rekord
        raise NotFound("rekord", encode(obj.id, [key[k] for k in ext.key]))
    return found


async def update(
    s: AsyncSession,
    obj: ObjectDef,
    before: ObjectRecord,
    clean: dict[str, Any],
    *,
    actor_id: str,
    run_id: str | None,
) -> ObjectRecord:
    ext, connector, conn = await _open(s, obj, run_id)
    _refuse(obj, ext.allow_update, "zmianę rekordów")
    changed = [k for k in _fields(obj) if (before.data or {}).get(k) != clean.get(k)]
    values = await _values(s, obj, clean, changed)
    key = decode(obj, ext, before.id)
    if not values:
        return before
    touched = await services.connectors.write_row(
        connector, conn, "update", ext.resource, key=key, values=values
    )
    if not touched["affected"]:
        raise NotFound("rekord", before.id)
    _audit(s, actor_id, "object_record.update", obj, before.id, run_id)
    key = {k: values.get(k, v) for k, v in key.items()}
    found = await _by_key(s, obj, ext, connector, conn, services.connectors.plain(key))
    if found is None:
        raise NotFound("rekord", before.id)
    return found


async def delete(s: AsyncSession, obj: ObjectDef, record_id: str, *, actor_id: str) -> None:
    ext, connector, conn = await _open(s, obj)
    _refuse(obj, ext.allow_delete, "usuwanie rekordów")
    done = await services.connectors.write_row(
        connector, conn, "delete", ext.resource, key=decode(obj, ext, record_id), values={}
    )
    if not done["affected"]:
        raise NotFound("rekord", record_id)
    _audit(s, actor_id, "object_record.delete", obj, record_id, None)


def _audit(
    s: AsyncSession, actor_id: str, action: str, obj: ObjectDef, record_id: str, run_id: str | None
) -> None:
    audit.record(
        s,
        action=action,
        actor_type=audit.ActorType.AGENT if run_id else audit.ActorType.USER,
        actor_id=actor_id,
        run_id=run_id,
        target_type="object_record",
        target_id=audit_id(record_id),
        data={"object_id": obj.id, "external": True},
    )


async def service_usage(s: AsyncSession, service_id: str) -> list[ObjectDef]:
    """Obiekty zewnętrzne korzystające z usługi."""
    rows = await s.scalars(select(ObjectDef).where(ObjectDef.external.is_not(None)))
    return [o for o in rows if (o.external or {}).get("service_id") == service_id]

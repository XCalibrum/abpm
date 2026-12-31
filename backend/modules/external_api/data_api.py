# SPDX-License-Identifier: LicenseRef-ABPM
"""Odczyt rekordów przez API zewnętrzne i jego opis OpenAPI.

Czytać można tylko obiekty z włączonym API i opublikowaną definicją. Pola poufne są zawsze zamaskowane, a pola
usunięte z definicji nie wychodzą wcale. Nie da się po polach poufnych filtrować ani sortować.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from modules import objects
from modules.identity import Permission, Principal

MAX_PAGE = 200
MAX_FILTERS = 20
MAX_LISTED = 1000
OPS = ("eq", "ne", "gt", "gte", "lt", "lte", "contains")


@dataclass(frozen=True)
class Reader:
    """Kto czyta: osoba przez aplikację (``principal``) albo klient API (``allowed`` = jego obiekty)."""

    actor_id: str
    principal: Principal | None = None
    allowed: frozenset[str] | None = None

    def require(self) -> None:
        if self.principal is not None:
            self.principal.require(Permission.RECORD_VIEW)


def _fields(obj: objects.ObjectDef) -> list[dict[str, Any]]:
    return [f for f in obj.fields if not f.get("hidden")]


async def readable(s: AsyncSession, reader: Reader) -> list[objects.ObjectDef]:
    """Obiekty (opublikowana definicja), które ten czytelnik może pobierać."""
    reader.require()
    ids = None if reader.allowed is None else list(reader.allowed)
    rows, _ = await objects.search(
        s, limit=MAX_LISTED, api_only=True, ids=ids, viewer=reader.principal
    )
    return [objects.live(o) for o in rows if o.published_fields is not None]


async def find(s: AsyncSession, reader: Reader, ref: str) -> objects.ObjectDef:
    """Obiekt po ApiName (także dawnym) albo id. Niedostępny wygląda jak nieistniejący."""
    reader.require()
    object_id = (await objects.ids_by_key(s)).get(ref, ref)
    try:
        obj = await objects.get(s, object_id)
    except NotFound:
        raise NotFound("obiekt", ref) from None
    hidden = reader.principal is not None and not objects.access.can_view(reader.principal, obj)
    if (
        hidden
        or not obj.api_enabled
        or (reader.allowed is not None and obj.id not in reader.allowed)
    ):
        raise NotFound("obiekt", ref)
    return objects.live(obj)


def describe(obj: objects.ObjectDef) -> dict[str, Any]:
    return {
        "key": obj.key,
        "id": obj.id,
        "name": obj.name,
        "description": obj.description,
        "fields": [
            {
                "key": f["key"],
                "label": f["label"],
                "type": f["type"],
                "required": bool(f.get("required")),
                "confidential": bool(f.get("confidential")),
                **(
                    {"options": [{"key": o["key"], "label": o["label"]} for o in f["options"]]}
                    if f.get("options")
                    else {}
                ),
            }
            for f in _fields(obj)
        ],
    }


def view(obj: objects.ObjectDef, rec: objects.ObjectRecord) -> dict[str, Any]:
    data = objects.records.record_dict(rec)
    values = objects.records.masked(obj, data["data"])
    return {
        "id": rec.id,
        "object": obj.key,
        "object_id": obj.id,
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
        "data": {f["key"]: values.get(f["key"]) for f in _fields(obj)},
    }


def _bad(message: str, path: str) -> ValidationFailed:
    return ValidationFailed(message, [Issue("external_api.bad_query", message, path)])


def _value(field: dict[str, Any], raw: str) -> Any:
    if field["type"] == "number":
        try:
            return float(raw.replace(",", "."))
        except ValueError:
            raise _bad(f"Pole „{field['key']}” wymaga liczby.", "filter") from None
    if field["type"] == "boolean":
        if raw.lower() not in ("true", "false"):
            raise _bad(f"Pole „{field['key']}” przyjmuje true albo false.", "filter")
        return raw.lower() == "true"
    return raw


def parse_filters(obj: objects.ObjectDef, raw: list[str]) -> list[objects.Filter]:
    """``filter=pole:operator:wartość`` (powtarzalny, warunki łączone „i”)."""
    if len(raw) > MAX_FILTERS:
        raise _bad(f"Najwyżej {MAX_FILTERS} filtrów.", "filter")
    fields = {f["key"]: f for f in _fields(obj)}
    out: list[objects.Filter] = []
    for item in raw:
        parts = item.split(":", 2)
        if len(parts) != 3 or parts[1] not in OPS:
            raise _bad(
                "Filtr ma postać pole:operator:wartość, operator: " + ", ".join(OPS) + ".",
                "filter",
            )
        key, op, value = parts
        field = fields.get(key)
        if field is None or field.get("confidential"):
            raise _bad(f"Po polu „{key}” nie można filtrować.", "filter")
        out.append(objects.Filter(field=key, op=op, value=_value(field, value)))
    return out


async def query(
    s: AsyncSession,
    obj: objects.ObjectDef,
    reader: Reader,
    *,
    filters: list[str],
    sort: str,
    desc: bool,
    limit: int,
    offset: int,
    updated_after: datetime | None,
) -> dict[str, Any]:
    if sort and sort in {f["key"] for f in _fields(obj) if f.get("confidential")}:
        raise _bad(f"Po polu „{sort}” nie można sortować.", "sort")
    if updated_after is not None and updated_after.tzinfo is None:
        updated_after = updated_after.replace(tzinfo=UTC)
    rows, total = await objects.records.query_records(
        s,
        obj,
        filters=parse_filters(obj, filters),
        sort=sort or None,
        desc=desc,
        limit=limit,
        offset=offset,
        updated_after=updated_after,
    )
    out = {
        "items": [view(obj, r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
    await _trace(s, obj, reader, [r.id for r in rows])
    return out


async def read(
    s: AsyncSession, obj: objects.ObjectDef, reader: Reader, record_id: str
) -> dict[str, Any]:
    rec = await objects.records.get_record(s, obj, record_id)
    out = view(obj, rec)
    await _trace(s, obj, reader, [rec.id])
    return out


async def _trace(
    s: AsyncSession, obj: objects.ObjectDef, reader: Reader, record_ids: list[str]
) -> None:
    """Ślad w historii dostępu rekordu, jak przy odczycie przez agenta."""
    if not record_ids:
        return
    objects.records.audit_read(s, obj, record_ids, actor_id=reader.actor_id, via="api")
    await s.commit()


# --- OpenAPI ---------------------------------------------------------------------------------------


def _schema(field: dict[str, Any]) -> dict[str, Any]:
    kind = field["type"]
    out: dict[str, Any]
    if field.get("confidential"):
        out = {"type": "string", "description": "pole poufne, wartość zamaskowana"}
    elif kind == "number":
        out = {"type": "number"}
    elif kind == "boolean":
        out = {"type": "boolean"}
    elif kind == "date":
        out = {"type": "string", "format": "date"}
    elif kind == "choice":
        out = {"type": "string", "enum": [o["key"] for o in field.get("options") or []]}
    elif kind == "multi":
        keys = [o["key"] for o in field.get("options") or []]
        out = {"type": "array", "items": {"type": "string", "enum": keys}}
    elif kind == "reference":
        out = {"type": "string", "description": "id rekordu innego obiektu"}
    elif kind == "file":
        out = {"type": "object", "description": "opis pliku (nazwa, rozmiar, typ)"}
    else:
        out = {"type": "string"}
    return {**out, "title": field["label"], "type": [out["type"], "null"]} | (
        {"enum": [*out["enum"], None]} if "enum" in out else {}
    )


def _param(name: str, schema: dict[str, Any], description: str) -> dict[str, Any]:
    return {"name": name, "in": "query", "schema": schema, "description": description}


def _json(schema: dict[str, Any]) -> dict[str, Any]:
    return {"content": {"application/json": {"schema": schema}}}


def _list_params(obj: objects.ObjectDef) -> list[dict[str, Any]]:
    names = [f["key"] for f in _fields(obj) if not f.get("confidential")]
    return [
        {
            **_param(
                "filter",
                {"type": "array", "items": {"type": "string"}, "maxItems": MAX_FILTERS},
                "pole:operator:wartość, np. "
                + (f"{names[0]}:contains:abc. " if names else "")
                + "Operatory: "
                + ", ".join(OPS)
                + ". Pola: "
                + (", ".join(names) or "brak")
                + ". Kilka warunków łączy „i”.",
            ),
            "style": "form",
            "explode": True,
        },
        _param(
            "sort",
            {"type": "string", "enum": [*names, "created_at", "updated_at"]},
            "Pole sortowania. Bez niego najnowsze pierwsze.",
        ),
        _param("desc", {"type": "boolean", "default": False}, "Malejąco."),
        _param(
            "limit",
            {"type": "integer", "minimum": 1, "maximum": MAX_PAGE, "default": 50},
            "Rozmiar strony.",
        ),
        _param("offset", {"type": "integer", "minimum": 0, "default": 0}, "Początek strony."),
        _param(
            "updated_after",
            {"type": "string", "format": "date-time"},
            "Tylko rekordy zmienione po tej chwili (do synchronizacji). Usunięte nie wracają.",
        ),
    ]


def openapi(
    items: list[objects.ObjectDef], *, server: str, authorize_url: str, version: str
) -> dict[str, Any]:
    """Opis OpenAPI 3.1 z osobnymi ścieżkami i typami pól dla każdego obiektu."""
    errors = {
        "401": {"description": "Brak albo nieważny token."},
        "404": {
            "description": "Nie ma takiego obiektu lub rekordu albo API obiektu jest wyłączone."
        },
        "422": {"description": "Błędny filtr albo sortowanie."},
    }
    paths: dict[str, Any] = {
        "/v1/objects": {
            "get": {
                "operationId": "listObjects",
                "summary": "Obiekty dostępne przez API",
                "responses": {"200": {"description": "Obiekty z polami"}, "401": errors["401"]},
            }
        }
    }
    schemas: dict[str, Any] = {}
    for obj in items:
        record = {
            "type": "object",
            "properties": {
                "id": {"type": "string"},
                "object": {"type": "string", "const": obj.key},
                "object_id": {"type": "string"},
                "created_at": {"type": "string", "format": "date-time"},
                "updated_at": {"type": "string", "format": "date-time"},
                "data": {
                    "type": "object",
                    "properties": {f["key"]: _schema(f) for f in _fields(obj)},
                },
            },
        }
        schemas[obj.key] = {**record, "title": obj.name}
        ref = {"$ref": f"#/components/schemas/{obj.key}"}
        page = {
            "type": "object",
            "properties": {
                "items": {"type": "array", "items": ref},
                "total": {"type": "integer"},
                "limit": {"type": "integer"},
                "offset": {"type": "integer"},
            },
        }
        paths[f"/v1/objects/{obj.key}/records"] = {
            "get": {
                "operationId": f"list_{obj.key}",
                "tags": [obj.name],
                "summary": f"Rekordy: {obj.name}",
                "description": obj.description,
                "parameters": _list_params(obj),
                "responses": {"200": {"description": "Strona rekordów", **_json(page)}, **errors},
            }
        }
        paths[f"/v1/objects/{obj.key}/records/{{record_id}}"] = {
            "get": {
                "operationId": f"get_{obj.key}",
                "tags": [obj.name],
                "summary": f"Jeden rekord: {obj.name}",
                "parameters": [
                    {
                        "name": "record_id",
                        "in": "path",
                        "required": True,
                        "schema": {"type": "string"},
                    }
                ],
                "responses": {"200": {"description": "Rekord", **_json(ref)}, **errors},
            }
        }
    scopes = {"data.read": "Czytać rekordy obiektów"}
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "XBPM Data API",
            "version": version,
            "description": (
                "Odczyt rekordów z XBPM. System zewnętrzny bierze token z adresu tokenu "
                "(grant_type=client_credentials, identyfikator i sekret klienta API z Ustawień) i wysyła go "
                "w nagłówku Authorization: Bearer."
            ),
        },
        "servers": [{"url": server}],
        "paths": paths,
        "components": {
            "schemas": schemas,
            "securitySchemes": {
                "client": {
                    "type": "oauth2",
                    "flows": {
                        "clientCredentials": {
                            "tokenUrl": f"{server}/oauth/token",
                            "scopes": scopes,
                        }
                    },
                },
                "user": {
                    "type": "oauth2",
                    "flows": {
                        "authorizationCode": {
                            "authorizationUrl": authorize_url,
                            "tokenUrl": f"{server}/oauth/token",
                            "scopes": scopes,
                        }
                    },
                },
            },
        },
        "security": [{"client": ["data.read"]}, {"user": ["data.read"]}],
    }

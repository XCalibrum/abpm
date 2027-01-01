# SPDX-License-Identifier: LicenseRef-ABPM
"""Zakres „objects”: narzędzia Budowniczego do definicji obiektów (A22). Bez usuwania."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import filter_expr
from app.core.errors import DomainError
from modules import audit, identity, mcp_gateway, objects, quick_actions
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for, parse

MAX_LIMIT = 50
OBJECT_TOOLS = (
    "builder_list_objects",
    "builder_get_object",
    "builder_create_object",
    "builder_update_object",
    "builder_publish_object",
    "builder_set_object_api",
    "builder_preview_external",
    "builder_set_object_source",
    "builder_query_records",
    "builder_record_access",
    "builder_save_record",
    "builder_list_views",
    "builder_save_view",
    "builder_list_related_lists",
    "builder_save_related_list",
    "builder_list_quick_actions",
    "builder_save_quick_action",
    "builder_list_record_triggers",
    "builder_save_record_trigger",
)
PERMISSION = identity.Permission.OBJECT_MANAGE
_ID = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
_SPEC = {
    "type": "object",
    "description": "pełna definicja obiektu, zob. builder_get_schema(object)",
}


_EXTERNAL = {
    "type": "object",
    "description": "{service_id, environment, source: table albo query, resource, query, key: [kolumny klucza], "
    "allow_create, allow_update, allow_delete, changed_field: klucz pola typu date z datą zmiany rekordu (zakłada "
    "usługę wyzwalającą „Rekord zewnętrzny”, puste ją usuwa)}",
}


def _id(args: dict[str, Any]) -> str:
    value = args.get("id")
    if not isinstance(value, str) or not value:
        raise DomainError("builder.bad_args", "Podaj id obiektu (tekst).")
    return value


def object_tools(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_objects(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            rows, total = await objects.search(
                s, str(args.get("q", "")), limit, offset, viewer=actor
            )
            items = [objects.summary(r) for r in rows]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def get_object(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            return objects.to_dict(await objects.access.load(s, actor, object_id))

    async def save(grant: mcp_gateway.Grant, args: dict[str, Any], object_id: str | None) -> Any:
        spec = parse(objects.ObjectSpec, args.get("spec"), "obiekt")
        action = "update" if object_id else "create"
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                obj = (
                    await objects.update(s, actor, object_id, spec)
                    if object_id
                    else await objects.create(s, actor, spec)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, f"builder.object.{action}", "object", obj.id)
            await s.commit()
            return {
                "id": obj.id,
                "link": link_for("object", obj.id),
                "name": obj.name,
                "published_version": obj.published_version,
                "has_unpublished_changes": objects.to_dict(obj)["has_unpublished_changes"],
                "fields": [
                    {"key": f["key"], "label": f["label"], "type": f["type"]}
                    for f in objects.to_dict(obj)["fields"]
                ],
            }

    async def create_object(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, None)

    async def update_object(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        return await save(grant, args, _id(args))

    async def publish_object(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                obj = await objects.publish(s, actor, object_id, str(args.get("note", "")))
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.publish", "object", obj.id)
            await s.commit()
            return {
                "id": obj.id,
                "link": link_for("object", obj.id),
                "published_version": obj.published_version,
            }

    async def set_object_api(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        enabled = args.get("enabled")
        if not isinstance(enabled, bool):
            raise DomainError("builder.bad_args", "Podaj enabled: true albo false.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                obj = await objects.set_api(s, actor, object_id, enabled)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.api", "object", obj.id)
            await s.commit()
            return {
                "id": obj.id,
                "link": link_for("object", obj.id),
                "api_enabled": obj.api_enabled,
                "records_path": f"/api/ext/v1/objects/{obj.key}/records",
            }

    async def record_access(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        record_id = args.get("record_id")
        if not isinstance(record_id, str) or not record_id:
            raise DomainError("builder.bad_args", "Podaj record_id (id rekordu).")
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.RECORD_VIEW)
            await objects.access.load(s, actor, object_id)
            obj = await objects.get_live(s, object_id)
            await objects.records.get_record(s, obj, record_id)
            rows, total = await audit.query(
                s,
                audit.AuditQuery(target_type="object_record", target_id=record_id),
                limit=limit,
                offset=offset,
            )
            return {"items": [audit.to_dict(r) for r in rows], "total": total}

    async def query_records(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        try:
            limit = max(1, min(int(args.get("limit", 20)), MAX_LIMIT))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        try:
            filters = filter_expr.parse(args.get("filters") or None)
        except ValueError:
            raise DomainError(
                "builder.bad_args",
                'filters musi być drzewem {"op": "and"|"or", "items": [...]} albo listą {field, op, value}.',
            ) from None
        sort = args.get("sort")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.RECORD_VIEW)
            await objects.access.load(s, actor, object_id)
            obj = await objects.get_live(s, object_id)
            try:
                rows, total = await objects.records.query_records(
                    s,
                    obj,
                    filters=filters,
                    sort=str(sort) if sort else None,
                    desc=bool(args.get("desc")),
                    limit=limit,
                    offset=offset,
                )
            except DomainError as exc:
                raise explain(exc) from None
            items = [{"id": r.id, **objects.records.masked(obj, r.data)} for r in rows]
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "has_more": offset + len(items) < total,
        }

    async def save_record(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        data = args.get("data")
        if not isinstance(data, dict):
            raise DomainError("builder.bad_args", "data musi być obiektem {klucz_pola: wartość}.")
        record_id = args.get("record_id")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, identity.Permission.RECORD_MANAGE)
            await ensure_quota(s, grant)
            await objects.access.load(s, actor, object_id)
            obj = await objects.get_live(s, object_id)
            try:
                if record_id:
                    rec = await objects.records.update_record(
                        s, obj, str(record_id), data, actor_id=actor.user_id, run_id=grant.run_id
                    )
                else:
                    rec = await objects.records.create_record(
                        s, obj, data, created_by=actor.user_id, run_id=grant.run_id
                    )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.record.save", "object_record", rec.id)
            await s.commit()
            return {"id": rec.id, "data": rec.data, "link": link_for("object", obj.id) + "/data"}

    async def list_views(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await objects.access.load(s, actor, object_id)
            rows = await objects.views.list_views(s, object_id)
            return {"items": [objects.views.to_dict(v) for v in rows]}

    async def save_view(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        spec = parse(objects.ListViewSpec, args.get("spec"), "widok listy")
        view_id = args.get("view_id")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            await objects.access.load(s, actor, object_id)
            obj = await objects.get_live(s, object_id)
            try:
                view = await objects.views.save_view(
                    s, actor, obj, spec, str(view_id) if view_id else None
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.view_save", "object", obj.id)
            await s.commit()
            return {
                **objects.views.to_dict(view),
                "link": f"{link_for('object', obj.id)}/data?view={view.id}",
            }

    async def list_related_lists(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await objects.access.load(s, actor, object_id)
            rows = await objects.related.list_lists(s, object_id)
            hidden = await objects.access.hidden_from(s, actor)
            rows = [v for v in rows if v.child_object_id not in hidden]
            found = [
                c
                for c in await objects.related.candidates(s, object_id)
                if c["object_id"] not in hidden
            ]
            return {
                "items": [await objects.related.describe(s, v) for v in rows],
                "candidates": [
                    {k: c[k] for k in ("object_id", "object_name", "field", "field_label")}
                    for c in found
                ],
            }

    async def save_related_list(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        spec = parse(objects.RelatedListSpec, args.get("spec"), "lista powiązana")
        list_id = args.get("list_id")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            obj = await objects.access.load(s, actor, object_id)
            try:
                item = await objects.related.save_list(
                    s, actor, obj, spec, str(list_id) if list_id else None
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.related_save", "object", obj.id)
            await s.commit()
            saved = await objects.related.describe(s, item)
            saved.pop("fields")
            return {**saved, "link": f"{link_for('object', obj.id)}/data"}

    async def list_quick_actions(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            obj = await objects.access.load(s, actor, object_id)
            rows = await quick_actions.list_actions(s, object_id)
            return {"items": [await quick_actions.describe(s, actor, obj, a) for a in rows]}

    async def save_quick_action(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        spec = parse(quick_actions.QuickActionSpec, args.get("spec"), "szybka akcja")
        action_id = args.get("action_id")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            obj = await objects.access.load(s, actor, object_id)
            try:
                item = await quick_actions.save(
                    s, actor, obj, spec, str(action_id) if action_id else None
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.quick_action_save", "object", obj.id)
            await s.commit()
            saved = await quick_actions.describe(s, actor, obj, item)
            return {**saved, "link": f"{link_for('object', obj.id)}/quick-actions/{item.id}"}

    async def list_record_triggers(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            obj = await objects.access.load(s, actor, object_id)
            rows = await quick_actions.record_triggers.list_triggers(s, object_id)
            return {
                "items": [
                    await quick_actions.record_triggers.describe(s, actor, obj, t) for t in rows
                ]
            }

    async def save_record_trigger(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        spec = parse(quick_actions.RecordTriggerSpec, args.get("spec"), "wyzwalacz rekordu")
        trigger_id = args.get("trigger_id")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            obj = await objects.access.load(s, actor, object_id)
            try:
                item = await quick_actions.record_triggers.save(
                    s, actor, obj, spec, str(trigger_id) if trigger_id else None
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.record_trigger_save", "object", obj.id)
            await s.commit()
            saved = await quick_actions.record_triggers.describe(s, actor, obj, item)
            return {**saved, "link": f"{link_for('object', obj.id)}/record-triggers/{item.id}"}

    async def preview_external(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        given = args.get("external")
        if not isinstance(given, dict):
            raise DomainError("builder.bad_args", "external to obiekt {service_id, resource}.")
        # klucz proponuje odpowiedź, więc w pytaniu może go nie być
        source = parse(
            objects.External, {**given, "key": given.get("key") or ["?"]}, "źródło obiektu"
        )
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            try:
                columns, key = await objects.external.columns_of(s, actor, source)
            except DomainError as exc:
                raise explain(exc) from None
            await s.commit()
        return {"columns": columns, "key": key, "fields": objects.external.suggest(columns)}

    async def set_source(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        object_id = _id(args)
        source = parse(objects.External, args.get("external"), "źródło obiektu")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, PERMISSION)
            await ensure_quota(s, grant)
            try:
                obj = await objects.set_external(s, actor, object_id, source)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(s, grant, "builder.object.source", "object", obj.id)
            await s.commit()
            return {
                "id": obj.id,
                "link": link_for("object", obj.id),
                "external": obj.external,
            }

    page = {
        "type": "object",
        "properties": {
            "q": {"type": "string", "description": "fragment nazwy"},
            "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
            "offset": {"type": "integer", "minimum": 0},
        },
    }
    return {
        t.name: t
        for t in (
            mcp_gateway.BuiltinTool(
                name="builder_list_objects",
                description="Lista obiektów (typów danych) z liczbą pól.",
                input_schema=page,
                handler=list_objects,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_get_object",
                description="Obiekt z polami (klucz, etykieta, typ, opcje).",
                input_schema=_ID,
                handler=get_object,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_publish_object",
                description=(
                    "Publikuje szkic obiektu jako nową wersję, według której działają rekordy i strony. "
                    "Po utworzeniu obiektu zapytaj użytkownika, czy opublikować, chyba że kazał to zrobić."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "note": {"type": "string"}},
                    "required": ["id"],
                },
                handler=publish_object,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_set_object_api",
                description=(
                    "Włącza albo wyłącza pobieranie rekordów obiektu przez API zewnętrzne (inne systemy). Włączaj "
                    "tylko na wyraźną prośbę użytkownika. Dostęp dostaje dopiero klient API z tym obiektem, którego "
                    "administrator dodaje w Ustawieniach (sekretu nie da się utworzyć stąd)."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "enabled": {"type": "boolean"}},
                    "required": ["id", "enabled"],
                },
                handler=set_object_api,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_preview_external",
                description=(
                    "Kolumny źródła obiektu zewnętrznego, proponowany klucz i gotowe fields do "
                    "builder_create_object. Źródło to tabela (source table, resource z builder_list_tables) albo "
                    "zapytanie tylko do odczytu i bez parametrów (source query, query). Nic nie zapisuje."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"external": _EXTERNAL},
                    "required": ["external"],
                },
                handler=preview_external,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_set_object_source",
                description=(
                    "Zmienia źródło i prawa zapisu obiektu zewnętrznego (external zawsze w całości). Działa od "
                    "razu. allow_create, allow_update i allow_delete włączaj tylko na wyraźną prośbę człowieka: "
                    "zapis trafia prosto do systemu źródłowego i nie da się go cofnąć. changed_field (pole typu date, najlepiej "
                    "z godziną) zakłada usługę wyzwalającą „Rekord zewnętrzny”, która startuje procesy dla zmienionych "
                    "rekordów, puste changed_field ją usuwa."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "external": _EXTERNAL},
                    "required": ["id", "external"],
                },
                handler=set_source,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_query_records",
                description=(
                    "Rekordy obiektu (tylko odczyt, najwyżej 50 na stronę). filters: drzewo "
                    '{"op": "and"|"or", "items": [{field, op, value} albo grupa]}, np. (A LUB B) I C, '
                    "op warunku: eq, ne, gt, gte, lt, lte, contains. sort: klucz pola, desc: true/false."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "filters": {"type": ["object", "array"]},
                        "sort": {"type": "string"},
                        "desc": {"type": "boolean"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                        "offset": {"type": "integer", "minimum": 0},
                    },
                    "required": ["id"],
                },
                handler=query_records,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_record_access",
                description=(
                    "Historia dostępu do rekordu (tylko odczyt, audyt bezpieczeństwa): kto i kiedy go odczytał "
                    "(action object_record.read, actor_type agent dla agentów i kroków procesu, run_id przebiegu "
                    "procesu, data.via step, agent albo context) oraz zmiany. Najnowsze pierwsze."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "record_id": {"type": "string"},
                        "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
                        "offset": {"type": "integer", "minimum": 0},
                    },
                    "required": ["id", "record_id"],
                },
                handler=record_access,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_save_record",
                description=(
                    "Dodaje rekord do obiektu (id obiektu, data = {klucz_pola: wartość}) albo aktualizuje "
                    "istniejący (podaj record_id, zmieniasz tylko przesłane pola). Wartości są walidowane typem pola."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "record_id": {"type": "string"},
                        "data": {"type": "object"},
                    },
                    "required": ["id", "data"],
                },
                handler=save_record,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_list_views",
                description="Widoki list rekordów obiektu (nazwa, kolumny, filtr, akcja „Uruchom proces”).",
                input_schema=_ID,
                handler=list_views,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_save_view",
                description=(
                    "Dodaje widok listy rekordów opublikowanego obiektu albo zmienia istniejący (podaj view_id, "
                    "spec zawsze w całości). spec: name, columns (klucze pól w kolejności kolumn), filters (drzewo "
                    "jak w builder_query_records, puste = wszystkie rekordy), run_action (przycisk „Uruchom "
                    "proces” przy rekordzie, domyślnie true). Widok działa od razu, bez publikacji."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "view_id": {"type": "string"},
                        "spec": {"type": "object"},
                    },
                    "required": ["id", "spec"],
                },
                handler=save_view,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_list_related_lists",
                description=(
                    "Listy powiązane obiektu (rekordy podrzędne na widoku rekordu) oraz candidates: "
                    "obiekty podrzędne z polem „Odwołanie” do tego obiektu."
                ),
                input_schema=_ID,
                handler=list_related_lists,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_save_related_list",
                description=(
                    "Dodaje listę powiązaną na widoku rekordu albo zmienia istniejącą (podaj list_id, spec "
                    "zawsze w całości). id: obiekt nadrzędny. spec: name, child_object_id, field (klucz pola "
                    "„Odwołanie” obiektu podrzędnego wskazującego obiekt nadrzędny), columns "
                    "[{field, link}] (link: hiperłącze do rekordu z listy, a przy polu „Odwołanie” do "
                    "wskazanego rekordu), run_action (uruchamianie procesów dla rekordów, także wielu "
                    "naraz, domyślnie true). Obiekt podrzędny musi być opublikowany."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu nadrzędnego"},
                        "list_id": {"type": "string"},
                        "spec": {"type": "object"},
                    },
                    "required": ["id", "spec"],
                },
                handler=save_related_list,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_list_quick_actions",
                description=(
                    "Szybkie akcje obiektu (menu na widoku rekordu uruchamiające proces) z uwagami "
                    "(problems), przez które akcja nie pojawia się w menu."
                ),
                input_schema=_ID,
                handler=list_quick_actions,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_save_quick_action",
                description=(
                    "Dodaje szybką akcję obiektu albo zmienia istniejącą (podaj action_id, spec zawsze w "
                    "całości). spec: label, description (co robi akcja), icon ("
                    + ", ".join(quick_actions.ICONS)
                    + "), "
                    "process_id (opublikowany proces startowany przez człowieka), params [{key, source, field, "
                    "value}] dla parametrów wejściowych procesu: source=field bierze pole rekordu (field), "
                    "source=value stałą (value), source=record sam rekord (tylko parametr typu record tego "
                    "obiektu). Wymagane parametry muszą mieć wartość. visibility: drzewo filtra na polach "
                    "rekordu jak w builder_query_records (puste = akcja zawsze widoczna). Działa od razu."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "action_id": {"type": "string"},
                        "spec": {"type": "object"},
                    },
                    "required": ["id", "spec"],
                },
                handler=save_quick_action,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_list_record_triggers",
                description=(
                    "Wyzwalacze rekordów obiektu (proces startuje sam po utworzeniu albo zmianie rekordu) z "
                    "uwagami (problems) i ostatnim uruchomieniem (last_run: status started, failed albo loop, "
                    "run_id przebiegu)."
                ),
                input_schema=_ID,
                handler=list_record_triggers,
                read_only=True,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_save_record_trigger",
                description=(
                    "Dodaje wyzwalacz rekordu obiektu albo zmienia istniejący (podaj trigger_id, spec zawsze w "
                    "całości). spec: label, description, enabled (false wyłącza), event (create: po utworzeniu "
                    "rekordu, update: po zmianie, both), process_id (opublikowany proces z parametrem typu "
                    "record tego obiektu), params jak w builder_save_quick_action, w tym obowiązkowo "
                    "{key: <parametr rekordu>, source: record}, condition: drzewo filtra na polach rekordu po "
                    "zapisie (puste = każdy rekord), fields: klucze pól, których zmiana uruchamia proces przy "
                    "update (puste = każda zmiana). Proces startuje w tle po zapisie rekordu z formularza, "
                    "strony, API i procesu, w imieniu osoby zapisującej wyzwalacz. Łańcuch wyzwalaczy kończy "
                    "się na głębokości "
                    + str(quick_actions.record_triggers.MAX_DEPTH)
                    + ". Działa od razu."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "id obiektu"},
                        "trigger_id": {"type": "string"},
                        "spec": {"type": "object"},
                    },
                    "required": ["id", "spec"],
                },
                handler=save_record_trigger,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_create_object",
                description=(
                    "Tworzy obiekt jako SZKIC (nazwa, pola). Klucze pól powstają z etykiet. Rekordy i strony "
                    "zaczną go używać dopiero po builder_publish_object. Pole daty może mieć date_format datetime, a "
                    "booking pilnuje, żeby rezerwacje się nie nakładały. Listy wyboru mogą mieć przejścia wartości, "
                    "zależności i typy obiektu, a spec.rules to reguły walidacji. Obiekt zewnętrzny (rekordy zostają w "
                    "bazie usługi): spec.external i pola z builder_preview_external."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"spec": _SPEC},
                    "required": ["spec"],
                },
                handler=create_object,
            ),
            mcp_gateway.BuiltinTool(
                name="builder_update_object",
                description=(
                    "Zapisuje SZKIC obiektu po id (pełna definicja), opublikowana wersja działa dalej. Typ pola zmienisz tylko na zgodny, "
                    "usunięte pole ukrywa dane, nie kasuje ich. Zachowaj klucze istniejących pól. Inny spec.key zmienia ApiName obiektu "
                    "(pusty zostawia obecny), a pakiety i pliki stron z dawnym ApiName nadal trafiają w ten obiekt."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}, "spec": _SPEC},
                    "required": ["id", "spec"],
                },
                handler=update_object,
            ),
        )
    }

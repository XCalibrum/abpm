# SPDX-License-Identifier: LicenseRef-ABPM
"""Eksport i import elementów konfiguracji jako JSON (``abpm.<rodzaj>/1``).

Odwołania do innych elementów (skille, agenci, usługi, obiekty…) są w pliku zapisane jako lista ``refs``
(id z instalacji źródłowej, rodzaj i nazwa). Przy imporcie każde odwołanie jest szukane po nazwie w docelowej
instalacji, a identyfikatory w treści podmieniane. Brakujący element to czytelny błąd z prośbą o import go najpierw.
Sekretów nie ma w pliku: poświadczenia występują tylko jako nazwa.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Issue, NotFound, ValidationFailed
from app.version import parse
from modules import (
    agents,
    comments,
    credentials,
    guides,
    local_commands,
    mcp_gateway,
    objects,
    pages,
    processes,
    services,
    triggers,
)
from modules.guides import service as guides_service
from modules.identity import Permission, Principal, access

KINDS = (
    "skill",
    "knowledge",
    "agent",
    "process",
    "service",
    "mcp",
    "object",
    "page",
    "credential",
    "trigger",
    "guide",
    "command",
)
PERMISSIONS: dict[str, Permission] = {
    "credential": Permission.CREDENTIAL_MANAGE,
    "skill": Permission.SKILL_MANAGE,
    "knowledge": Permission.SKILL_MANAGE,
    "agent": Permission.AGENT_MANAGE,
    "process": Permission.PROCESS_MANAGE,
    "service": Permission.SERVICE_MANAGE,
    "mcp": Permission.MCP_MANAGE,
    "object": Permission.OBJECT_MANAGE,
    "page": Permission.OBJECT_MANAGE,
    "trigger": Permission.TRIGGER_MANAGE,
    "guide": Permission.GUIDE_MANAGE,
    "command": Permission.COMMAND_MANAGE,
}
LABELS = {
    "skill": "skilla",
    "knowledge": "źródła wiedzy",
    "agent": "agenta",
    "process": "procesu",
    "service": "usługi",
    "mcp": "serwera MCP",
    "credential": "poświadczenia",
    "object": "obiektu",
    "page": "strony",
    "trigger": "wyzwalacza",
    "guide": "przewodnika",
    "command": "komendy lokalnej",
}
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


#: od której wersji aplikacji dany rodzaj elementu jest w eksporcie (brak wpisu: od początku)
KIND_SINCE = {"trigger": "0.1.8", "guide": "0.1.8", "command": "0.2.6"}
BASE_VERSION = "0.1.0"


def min_version(kinds: Any) -> str:
    """Najniższa wersja aplikacji, która przyjmie plik z takimi rodzajami elementów (pole ``min_version``)."""
    return max((KIND_SINCE.get(k, BASE_VERSION) for k in kinds), key=parse, default=BASE_VERSION)


def format_of(kind: str) -> str:
    return f"abpm.{kind}/1"


async def catalog(s: AsyncSession, actor: Principal | None = None) -> dict[str, tuple[str, str]]:
    """Elementy, do których coś może się odwoływać: id → (rodzaj, nazwa). Z ``actor`` bez cudzych prywatnych
    elementów rodzajów z ``_GUARDED``."""
    out: dict[str, tuple[str, str]] = {}
    tables: tuple[tuple[str, Any, str], ...] = (
        ("agent", agents.Agent, "name"),
        ("skill", agents.LibrarySkill, "name"),
        ("knowledge", agents.LibraryKnowledge, "title"),
        ("service", services.Service, "name"),
        ("mcp", mcp_gateway.McpServer, "name"),
        ("credential", credentials.Credential, "name"),
        ("object", objects.ObjectDef, "name"),
        ("process", processes.Process, "name"),
        ("trigger", triggers.TriggerService, "name"),
        ("guide", guides.Guide, "name"),
    )
    for kind, model, column in tables:
        for row in await s.scalars(select(model)):
            if (
                actor is not None
                and kind in _GUARDED
                and not access.can_view(actor, row.owner_id, row.visibility, row.id)
            ):
                continue
            out[str(row.id)] = (kind, str(getattr(row, column)))
    # komendę rozpoznaje jej identyfikator (to on stoi w skillu jako ``cmd:<id>``), nie nazwa
    for command_id in await s.scalars(select(local_commands.LocalCommand.id)):
        out[str(command_id)] = ("command", str(command_id))
    return out


async def _spec_of(s: AsyncSession, kind: str, item_id: str) -> dict[str, Any]:
    if kind == "skill":
        return agents.as_skill_in(await agents.get_skill(s, item_id)).model_dump()
    if kind == "knowledge":
        k = await agents.get_knowledge(s, item_id)
        # z ustawień przenosi się tylko zgoda na zmiany plików w katalogu (reszta zależy od instalacji)
        writable = k.kind == "dir" and bool((k.config or {}).get("writable"))
        return agents.KnowledgeIn(
            kind=k.kind,
            title=k.title,
            value=k.value,
            credential_id=k.credential_id,
            config=agents.KnowledgeConfig(writable=True) if writable else None,
        ).model_dump()
    if kind == "agent":
        return agents.AgentSpec.model_validate((await agents.get(s, item_id)).spec).model_dump()
    if kind == "process":
        return processes.ProcessSpec.model_validate(
            (await processes.get(s, item_id)).spec
        ).model_dump()
    if kind == "mcp":
        return await mcp_gateway.export_spec(s, await mcp_gateway.get_server(s, item_id))
    if kind == "object":
        return objects.export_object(await objects.get(s, item_id))
    if kind == "page":
        return await pages.export_page(s, await pages.get(s, item_id))
    if kind == "credential":
        return credentials.export_spec(await credentials.get(s, item_id))
    if kind == "trigger":
        return await _trigger_spec(s, item_id)
    if kind == "command":
        return local_commands.export_spec(await local_commands.get(s, item_id))
    svc = await services.get(s, item_id)
    return {
        "name": svc.name,
        "base_url": svc.base_url,
        "source_format": svc.format,
        "credential_id": svc.credential_id,
        "operations": svc.operations,
        "settings": svc.settings,
    }


#: rodzaje wyzwalaczy, które da się przenieść (reszta zależy od brokerów i poświadczeń środowiska)
TRIGGER_KINDS = ("schedule", "webhook")
_TOKEN_KEYS = ("token_hash", "token_sealed")


async def _trigger_spec(s: AsyncSession, item_id: str) -> dict[str, Any]:
    """Harmonogram (cron) albo webhook: nazwa, nazwa zdarzenia i ustawienia bez tokenu. Po imporcie jest wyłączony."""
    svc = await triggers.get(s, item_id)
    if svc.kind not in TRIGGER_KINDS:
        raise ValidationFailed(
            "Tego wyzwalacza nie da się wyeksportować.",
            [Issue("transfer.trigger_kind", "Eksport obsługuje harmonogram i webhook.", "kind")],
        )
    config = {k: v for k, v in svc.config.items() if k not in _TOKEN_KEYS}
    if triggers.credential_ids(config):
        raise ValidationFailed(
            "Tego wyzwalacza nie da się wyeksportować.",
            [Issue("transfer.trigger_credential", "Wyzwalacz używa poświadczenia.", "config")],
        )
    return {
        "name": svc.name,
        "kind": svc.kind,
        "event_name": svc.event_name,
        "config": config,
    }


#: rodzaje, których eksport sprawdza widoczność elementu
_GUARDED: dict[str, Any] = {
    "agent": agents.Agent,
    "skill": agents.LibrarySkill,
    "process": processes.Process,
    "trigger": triggers.TriggerService,
    "guide": guides.Guide,
    "knowledge": agents.LibraryKnowledge,
    "service": services.Service,
    "mcp": mcp_gateway.McpServer,
    "credential": credentials.Credential,
    "object": objects.ObjectDef,
}


#: rodzaje, do których można dopisać komentarze w pliku (zgodnie z rodzajami komentarzy w API)
COMMENTABLE = {"skill", "knowledge", "agent", "process", "service", "mcp", "credential"}


async def _refs_in(
    s: AsyncSession, actor: Principal | None, spec: dict[str, Any], item_id: str
) -> list[dict[str, Any]]:
    # odwołania bez nazw cudzych prywatnych elementów (sam identyfikator zostaje w treści)
    known = await catalog(s, actor)
    text = json.dumps(spec, ensure_ascii=False)
    return [
        {"id": ref, "kind": known[ref][0], "name": known[ref][1]}
        for ref in sorted(set(UUID.findall(text)))
        if ref in known and ref != item_id
    ]


async def references(s: AsyncSession, kind: str, item_id: str) -> list[dict[str, Any]]:
    """Elementy, na które wskazuje zasób (dla udostępniania). Działa także dla tego, czego nie da się
    wyeksportować: przewodnik nie ma zależności, a z wyzwalacza liczy się sama konfiguracja."""
    if kind == "guide":
        return []
    if kind == "trigger":
        spec = {"config": (await triggers.get(s, item_id)).config}
    else:
        spec = await _spec_of(s, kind, item_id)
    return await _refs_in(s, None, spec, item_id)


async def export_item(
    s: AsyncSession,
    kind: str,
    item_id: str,
    actor: Principal | None = None,
    *,
    with_comments: bool = False,
) -> dict[str, Any]:
    if kind not in KINDS:
        raise NotFound("rodzaj elementu", kind)
    if actor is not None and kind in _GUARDED:
        row = await s.get(_GUARDED[kind], item_id)
        if row is not None:
            access.ensure_view(actor, row, LABELS[kind])
    if kind == "guide":
        if actor is None:
            raise NotFound("przewodnik", item_id)
        file = await guides_service.export(s, actor, item_id)
        return {
            **{k: v for k, v in file.items() if k != "format"},
            "format": format_of(kind),
            "min_version": min_version([kind]),
            "refs": [],
        }
    spec = await _spec_of(s, kind, item_id)
    refs = await _refs_in(s, actor, spec, item_id)
    out = {**spec, "format": format_of(kind), "min_version": min_version([kind]), "refs": refs}
    if with_comments and kind in COMMENTABLE:
        found = await comments.export_comments(s, kind, item_id)
        if found:
            out["comments"] = found
    return out


def _bad(code: str, message: str, path: str = "") -> ValidationFailed:
    return ValidationFailed("Popraw plik importu.", [Issue(code, message, path)])


async def _resolve(
    s: AsyncSession, actor: Principal, kind: str, payload: dict[str, Any]
) -> dict[str, Any]:
    if payload.get("format") != format_of(kind):
        raise _bad("transfer.bad_format", f"Oczekiwano formatu {format_of(kind)}.", "format")
    refs = payload.get("refs") or []
    if not isinstance(refs, list) or not all(isinstance(r, dict) for r in refs):
        raise _bad("transfer.bad_refs", "Lista odwołań w pliku jest niepoprawna.", "refs")
    known = await catalog(s, actor)
    by_name = {(k, n): i for i, (k, n) in known.items()}
    mapping: dict[str, str] = {}
    issues: list[Issue] = []
    for n, ref in enumerate(refs):
        old, rkind, name = ref.get("id"), str(ref.get("kind")), str(ref.get("name"))
        if not isinstance(old, str) or not UUID.fullmatch(old):
            issues.append(Issue("transfer.bad_refs", "Niepoprawne odwołanie.", f"refs.{n}"))
        elif (rkind, name) in by_name:
            mapping[old] = by_name[(rkind, name)]
        else:
            label = LABELS.get(rkind, "elementu")
            issues.append(
                Issue(
                    "transfer.missing",
                    f"Brakuje {label} „{name}”. Zaimportuj go albo utwórz najpierw.",
                    f"refs.{n}",
                )
            )
    if issues:
        raise ValidationFailed("Nie da się zaimportować elementu.", issues)
    body = {
        k: v for k, v in payload.items() if k not in ("format", "refs", "comments", "min_version")
    }
    text = UUID.sub(lambda m: mapping.get(m.group(0), m.group(0)), json.dumps(body))
    result: dict[str, Any] = json.loads(text)
    return result


async def import_item(
    s: AsyncSession, actor: Principal, kind: str, payload: dict[str, Any]
) -> dict[str, str]:
    """Tworzy nowy element z pliku (i komentarze z klucza ``comments``, jeśli plik je ma)."""
    made = await _create_item(s, actor, kind, payload)
    if kind in COMMENTABLE and payload.get("comments"):
        await comments.import_comments(s, actor, kind, made["id"], payload["comments"])
    return made


async def _create_item(
    s: AsyncSession, actor: Principal, kind: str, payload: dict[str, Any]
) -> dict[str, str]:
    """Tworzy nowy element z pliku. Element o tej samej nazwie już istnieje = konflikt (nic nie nadpisujemy)."""
    if kind not in KINDS:
        raise NotFound("rodzaj elementu", kind)
    body = await _resolve(s, actor, kind, payload)
    try:
        if kind == "skill":
            skill = await agents.create_skill(s, actor, agents.SkillIn.model_validate(body))
            return {"id": skill.id, "kind": kind, "name": skill.name}
        if kind == "knowledge":
            item = await agents.create_knowledge(s, actor, agents.KnowledgeIn.model_validate(body))
            return {"id": item.id, "kind": kind, "name": item.title}
        if kind == "agent":
            agent = await agents.create_agent(s, actor, agents.AgentSpec.model_validate(body))
            return {"id": agent.id, "kind": kind, "name": agent.name}
        if kind == "process":
            # import nie włącza powłoki przy danych spoza firmy (A46): robi to człowiek w edytorze
            spec = processes.ProcessSpec.model_validate({**body, "foreign_shell": False})
            process = await processes.create_process(s, actor, spec)
            return {"id": process.id, "kind": kind, "name": process.name}
        if kind == "mcp":
            server = await mcp_gateway.import_spec(s, actor, body)
            return {"id": server.id, "kind": kind, "name": server.name}
        if kind == "object":
            obj = await objects.import_object(s, actor, {"format": "abpm.object/1", **body})
            return {"id": obj.id, "kind": kind, "name": obj.name}
        if kind == "page":
            page = await pages.import_page(s, actor, {"format": "abpm.page/1", **body})
            return {"id": page.id, "kind": kind, "name": page.name}
        if kind == "credential":
            cred = await credentials.create_template(
                s,
                name=str(body.get("name", "")),
                kind=str(body.get("kind", "")),
                meta=body.get("meta") or {},
                actor=actor,
            )
            return {"id": cred.id, "kind": kind, "name": cred.name}
        if kind == "trigger":
            await triggers.check_credentials(s, actor, body.get("config") or {})
            made, _ = await triggers.create(
                s,
                actor,
                name=str(body.get("name", "")),
                kind=str(body.get("kind", "")),
                event_name=str(body.get("event_name", "")),
                config=body.get("config") or {},
                enabled=False,
            )
            return {"id": made.id, "kind": kind, "name": made.name}
        if kind == "command":
            command = local_commands.parse(body)
            await local_commands.save(
                s,
                command,
                create=True,
                user_id=actor.user_id,
                username=actor.username,
                commit=False,
                action="local_command.import",
            )
            return {"id": command.id, "kind": kind, "name": command.id}
        if kind == "guide":
            done = await guides_service.import_guide(s, actor, {"format": format_of(kind), **body})
            made_guide = {
                "id": done["guide"]["id"],
                "kind": kind,
                "name": done["guide"]["name"],
            }
            if note := guides_service.listen_note(done["listen_skipped"]):
                made_guide["note"] = note
            return made_guide
        svc = await services.create_service(
            s,
            actor=actor,
            definition={
                "title": body.get("name", ""),
                "base_url": body.get("base_url", ""),
                "operations": body.get("operations") or {},
                "format": body.get("source_format") or "manual",
            },
            name=body.get("name"),
            base_url=body.get("base_url"),
            source_url=None,
            credential_id=body.get("credential_id"),
            settings=body.get("settings"),
        )
        return {"id": svc.id, "kind": kind, "name": svc.name}
    except ValidationError as exc:
        raise ValidationFailed(
            "Popraw plik importu.",
            [
                Issue("transfer.invalid", str(e["msg"]), ".".join(str(x) for x in e["loc"]))
                for e in exc.errors()
            ],
        ) from None


BUNDLE_FORMAT = "abpm.bundle/1"
#: pozostałe elementy pakietu w kolejności importu (odwołania do wcześniejszych rozwiązywane po nazwie)
BUNDLE_ITEMS = (
    ("services", "service"),
    ("knowledge", "knowledge"),
    ("skills", "skill"),
    ("agents", "agent"),
    ("processes", "process"),
)


async def import_bundle(
    s: AsyncSession, actor: Principal, payload: dict[str, Any]
) -> dict[str, list[str]]:
    """Pakiet obiektów i stron (``abpm.bundle/1``): tworzy i publikuje to, czego jeszcze nie ma (obiekt rozpoznany po
    kluczu, strona po nazwie), więc import można powtarzać. Zwraca nazwy ``created`` i ``skipped``."""
    if payload.get("format") != BUNDLE_FORMAT:
        raise _bad("transfer.bad_format", f"Oczekiwano formatu {BUNDLE_FORMAT}.", "format")
    # każdy rodzaj elementów pakietu wymaga tego samego uprawnienia co jego pojedynczy import
    needed = {Permission.OBJECT_MANAGE} | {
        PERMISSIONS[kind] for key, kind in BUNDLE_ITEMS if payload.get(key)
    }
    for perm in sorted(needed):
        actor.require(perm)
    publish = actor.can(Permission.PROCESS_PUBLISH)
    created: list[str] = []
    skipped: list[str] = []
    try:
        for raw in payload.get("objects") or []:
            spec = objects.ObjectSpec.model_validate(raw)
            if spec.key in await objects.ids_by_key(s):
                skipped.append(spec.name)
                continue
            obj = await objects.create(s, actor, spec)
            await objects.publish(s, actor, obj.id, "Import pakietu")
            created.append(spec.name)
        imported: list[tuple[str, dict[str, Any]]] = []
        for raw in payload.get("pages") or []:
            name = str(raw.get("name", ""))
            if await s.scalar(select(pages.Page.id).where(pages.Page.name == name)):
                skipped.append(name)
                continue
            page = await pages.import_page(s, actor, {**raw, "format": "abpm.page/1"})
            imported.append((page.id, raw))
            created.append(name)
        for page_id, raw in imported:  # strony mogą wskazywać na siebie nawzajem
            await pages.link_imported(s, page_id, raw)
            await pages.publish(s, actor, page_id, "Import pakietu")
        object_ids = await objects.ids_by_key(s)
        for raw in payload.get("records") or []:
            obj_id = object_ids.get(str(raw.get("object")))
            if obj_id is None:
                raise _bad("transfer.missing", f"Brakuje obiektu „{raw.get('object')}”.", "records")
            _rec, new = await objects.records.upsert_by_keys(
                s,
                await objects.get_live(s, obj_id),
                [str(raw.get("key", ""))],
                dict(raw.get("data") or {}),
                created_by="bundle",
            )
            if new:
                created.append(f"{raw.get('object')}: {raw['data'].get(raw.get('key'))}")
        for key, kind in BUNDLE_ITEMS:
            for raw in payload.get(key) or []:
                name = str(raw.get("name") or raw.get("title") or "")
                known = {(k, n) for k, n in (await catalog(s)).values()}
                if (kind, name) in known:
                    skipped.append(name)
                    continue
                made = await import_item(
                    s, actor, kind, {"format": format_of(kind), "refs": [], **raw}
                )
                if kind == "process" and publish:  # bez prawa publikacji proces zostaje szkicem
                    await processes.publish_process(s, actor, made["id"], "Import pakietu")
                created.append(made["name"])
    except ValidationError as exc:
        raise ValidationFailed(
            "Popraw plik importu.",
            [
                Issue("transfer.invalid", str(e["msg"]), ".".join(str(x) for x in e["loc"]))
                for e in exc.errors()
            ],
        ) from None
    return {"created": created, "skipped": skipped}

# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia Budowniczego dla katalogu pakietów MCP i paczek agentów tematycznych.

Agent przegląda katalog, instaluje tylko pakiety HTTP bez zmiennych środowiskowych (poświadczenie wskazuje przez
``credential_id``), eksportuje i importuje pliki pakietów. Polecenia stdio i wartości zmiennych wpisuje człowiek.
Odinstalowanie działa tylko w rozmowie z agentem i tylko dla serwerów utworzonych w tej rozmowie.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, identity, mcp_gateway, services, settings
from modules.builder import session
from modules.builder.helpers import actor_for, audit_write, ensure_quota, explain, link_for
from modules.builder.targets import require_session

MCP_PACKAGE_TOOLS = (
    "builder_list_mcp_packages",
    "builder_get_mcp_package",
    "builder_install_mcp_package",
    "builder_uninstall_mcp_package",
    "builder_export_mcp_package",
    "builder_import_mcp_package",
    "builder_list_agent_packages",
    "builder_get_agent_package",
    "builder_list_portal_packages",
    "builder_install_agent_package",
)
CATALOG_LINK = "/config/mcp"
_PERM = identity.Permission.MCP_MANAGE


def _str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DomainError("builder.bad_args", f"Podaj „{key}” (tekst).")
    return value.strip()


def _opt(args: dict[str, Any], key: str) -> str:
    value = args.get(key, "")
    if not isinstance(value, str):
        raise DomainError("builder.bad_args", f"„{key}” to tekst.")
    return value


def _plain(value: Any) -> Any:
    """Klucze ``credential*`` maskuje redakcja wyników narzędzi, więc w odpowiedziach dla agenta to ``auth*``."""
    if isinstance(value, dict):
        return {str(k).replace("credential", "auth"): _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def _short(view: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "slug",
        "name",
        "provider",
        "group",
        "transport",
        "credential_kind",
        "readiness",
        "tools_count",
        "version",
    )
    out: dict[str, Any] = _plain(
        {
            **{k: view[k] for k in keys},
            "installed": [x["server_id"] for x in view["installed"]],
        }
    )
    return out


def mcp_package_tools(
    sessionmaker: async_sessionmaker[AsyncSession], gateway: services.ServiceGateway
) -> dict[str, mcp_gateway.BuiltinTool]:
    async def list_packages(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), 50))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            result = await mcp_gateway.list_packages(
                s,
                q=_opt(args, "q"),
                letter=_opt(args, "letter"),
                group=_opt(args, "group"),
                provider=_opt(args, "provider"),
                credential_kind=_opt(args, "credential_kind"),
                readiness=_opt(args, "readiness"),
                installed=_opt(args, "installed"),
                limit=limit,
                offset=offset,
            )
            items = [_short(x) for x in result["items"]]
            return {
                "items": items,
                "total": result["total"],
                "has_more": offset + len(items) < result["total"],
                "groups": result["groups"],
                "auth_kinds": result["credential_kinds"],
                "uwaga": "readiness=ready oznacza znany transport MCP, catalog oznacza pozycję bez zweryfikowanego "
                "serwera (nie da się jej zainstalować).",
            }

    async def list_portal(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        try:
            limit = max(1, min(int(args.get("limit", 20)), 50))
            offset = max(0, int(args.get("offset", 0)))
        except (TypeError, ValueError):
            raise DomainError("builder.bad_args", "limit i offset muszą być liczbami.") from None
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            online = bool(await settings.get_value(s, settings.PACKS_ONLINE))
        state = await mcp_gateway.portal.load(gateway.http, online=online)
        result = mcp_gateway.portal.listing(
            state,
            q=_opt(args, "q"),
            kind=_opt(args, "kind"),
            letter=_opt(args, "letter")[:1],
            limit=limit,
            offset=offset,
        )
        items = [
            {
                k: x[k]
                for k in ("slug", "kind", "name", "category", "version", "min_version", "supported")
            }
            for x in result["items"]
        ]
        return {
            "items": items,
            "total": result["total"],
            "has_more": offset + len(items) < result["total"],
            "online": result["online"],
            "fetched_at": result["fetched_at"],
            "error": result["error"],
            "uwaga": "Katalog z portalu jest tylko do przeglądania. Instaluje je człowiek w Konfiguracja, MCP, "
            "Wybierz z gotowych. Pobieranie z internetu włącza administrator w Ustawieniach.",
        }

    async def install_agent_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        slug = _str(args, "slug")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            try:
                await ensure_quota(s, grant)
                plan = await mcp_gateway.agent_package_plan(s, slug)
                spec = plan["spec"]
                name = _opt(args, "name").strip() or spec["name"]
                rules = "\n".join(f"- {r}" for r in spec["rules"])
                examples = "\n".join(f"- {x}" for x in spec["examples"])
                skill = await agents.create_skill(
                    s,
                    actor,
                    agents.SkillIn(
                        name=name,
                        instructions=f"{spec['system_prompt']}\n\nZasady:\n{rules}\n\nPrzykładowe zadania:\n{examples}",
                        mcp_servers=plan["server_ids"],
                    ),
                )
                agent = await agents.create_agent(
                    s,
                    actor,
                    agents.AgentSpec(
                        name=name,
                        description=spec["description"],
                        goal=spec["system_prompt"],
                        model=spec["model"],
                        skills=[skill.id],
                    ),
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s, grant, "builder.agent_package.install", "agent_package", slug, agent_id=agent.id
            )
            await session.register(s, grant, "skill", skill.id, name, link_for("skill", skill.id))
            await session.register(s, grant, "agent", agent.id, name, link_for("agent", agent.id))
            await s.commit()
            return {
                "agent_id": agent.id,
                "skill_id": skill.id,
                "name": name,
                "link": link_for("agent", agent.id),
            }

    async def get_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            try:
                return _plain(await mcp_gateway.get_package(s, _str(args, "slug")))
            except DomainError as exc:
                raise explain(exc) from None

    async def install(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        slug = _str(args, "slug")
        credential_id = args.get("credential_id")
        if credential_id is not None and not isinstance(credential_id, str):
            raise DomainError("builder.bad_args", "credential_id to identyfikator poświadczenia.")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            try:
                view = await mcp_gateway.get_package(s, slug)
                config = view["config"] or {}
                if config.get("kind") == "stdio":
                    raise DomainError(
                        "builder.needs_human",
                        f"Pakiet {view['name']} uruchamia polecenie na serwerze XBPM "
                        f"({config.get('command')}). Zatwierdza je człowiek w UI: {CATALOG_LINK}.",
                    )
                if any(e["required"] for e in config.get("env") or []):
                    raise DomainError(
                        "builder.needs_human",
                        f"Pakiet {view['name']} wymaga wartości zmiennych środowiskowych. "
                        f"Wpisuje je człowiek w UI: {CATALOG_LINK}.",
                    )
                await ensure_quota(s, grant)
                result = await mcp_gateway.install_package(
                    s,
                    actor,
                    slug,
                    gateway=gateway,
                    name=args.get("name") if isinstance(args.get("name"), str) else None,
                    credential_id=credential_id,
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s, grant, "builder.mcp_package.install", "mcp_package", slug, server_id=result["id"]
            )
            await session.register(
                s, grant, "mcp", result["id"], result["name"], link_for("mcp", result["id"])
            )
            await s.commit()
            return {**result, "link": link_for("mcp", result["id"])}

    async def uninstall(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        slug = _str(args, "slug")
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            if await session.conversation_of(s, grant) is None:
                raise DomainError(
                    "builder.no_session",
                    "Odinstalowanie działa tylko w rozmowie z agentem w trybie przewodnika.",
                )
            try:
                view = await mcp_gateway.get_package(s, slug)
                server_ids = [x["server_id"] for x in view["installed"]]
                if not server_ids:
                    raise DomainError("builder.not_found", "Ten pakiet nie jest zainstalowany.")
                for server_id in server_ids:
                    await session.require_owned(
                        s, grant, "mcp", server_id, link_for("mcp", server_id)
                    )
                await ensure_quota(s, grant)
                count = await mcp_gateway.uninstall_package(s, actor, slug)
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            audit_write(
                s, grant, "builder.mcp_package.uninstall", "mcp_package", slug, servers=count
            )
            for server_id in server_ids:
                await session.mark_deleted(s, grant, "mcp", server_id)
            await s.commit()
            return {"uninstalled": count, "slug": slug}

    async def describe_uninstall(grant: mcp_gateway.Grant, args: dict[str, Any]) -> tuple[str, str]:
        """Co zniknie przy odinstalowaniu (A46: przy obcej treści decyduje człowiek)."""
        slug = _str(args, "slug")
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            await require_session(s, grant, "Odinstalowanie")
            view = await mcp_gateway.get_package(s, slug)
            server_ids = sorted(x["server_id"] for x in view["installed"])
            if not server_ids:
                raise DomainError("builder.not_found", "Ten pakiet nie jest zainstalowany.")
            for server_id in server_ids:
                await session.require_owned(s, grant, "mcp", server_id, link_for("mcp", server_id))
            return f"pakiet MCP „{view.get('name') or slug}”", ",".join(server_ids)

    async def export_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            slug = _opt(args, "slug").strip()
            try:
                doc = (
                    await mcp_gateway.export_package_doc(s, slug)
                    if slug
                    else await mcp_gateway.export_package_catalog(s)
                )
            except DomainError as exc:
                raise explain(exc) from None
            return {
                "format": doc["format"],
                "file_text": json.dumps(doc, ensure_ascii=False),
                "uwaga": "Cały plik jest w file_text. Do importu przekaż go jako text.",
            }

    async def import_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        document = args.get("document")
        if document is None and isinstance(args.get("text"), str):
            try:
                document = json.loads(args["text"])
            except ValueError:
                raise DomainError("builder.bad_args", "„text” nie jest poprawnym JSON.") from None
        if not isinstance(document, dict):
            raise DomainError(
                "builder.bad_args",
                "Podaj „text” (treść pliku abpm.mcp-package/1 albo abpm.mcp-catalog/1).",
            )
        on_conflict = args.get("on_conflict", "skip")
        policy = gateway.http.policy
        async with sessionmaker() as s:
            actor = await actor_for(s, grant, _PERM)
            try:
                if args.get("dry_run", True) is not False:
                    preview = await mcp_gateway.preview_packages(s, document, policy)
                    return {
                        **preview,
                        "nastepny_krok": "Pokaż podgląd człowiekowi. Zapis: to samo narzędzie z dry_run=false. "
                        "Import dodaje tylko wpisy katalogu, niczego nie instaluje ani nie uruchamia.",
                    }
                await ensure_quota(s, grant)
                result = await mcp_gateway.import_packages(
                    s, actor, document, policy, on_conflict=str(on_conflict)
                )
            except DomainError as exc:
                await s.rollback()
                raise explain(exc) from None
            created = [x["slug"] for x in result["items"] if x["result"] == "created"]
            audit_write(
                s, grant, "builder.mcp_package.import", "mcp_package", None, created=len(created)
            )
            await s.commit()
            return result

    async def list_agent_packages(grant: mcp_gateway.Grant, _args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            return {
                "items": [
                    await mcp_gateway.agent_package_view(s, x["slug"])
                    for x in mcp_gateway.agent_packages()
                ]
            }

    async def get_agent_package(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            await actor_for(s, grant, _PERM)
            try:
                return await mcp_gateway.agent_package_view(s, _str(args, "slug"))
            except DomainError as exc:
                raise explain(exc) from None

    text = {"type": "string"}
    slug_only = {"type": "object", "properties": {"slug": text}, "required": ["slug"]}
    return {
        "builder_list_mcp_packages": mcp_gateway.BuiltinTool(
            name="builder_list_mcp_packages",
            description=(
                "Katalog gotowych pakietów MCP (aplikacje i usługi). Szukanie po nazwie (q), literze, grupie, dostawcy, "
                "rodzaju poświadczenia i gotowości, strony limit i offset. Bez sekretów."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "q": text,
                    "letter": {"type": "string", "description": "pierwsza litera nazwy"},
                    "group": text,
                    "provider": text,
                    "credential_kind": text,
                    "readiness": {"type": "string", "enum": ["ready", "catalog"]},
                    "installed": {"type": "string", "enum": ["yes", "no"]},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                    "offset": {"type": "integer", "minimum": 0},
                },
            },
            handler=list_packages,
            read_only=True,
        ),
        "builder_list_portal_packages": mcp_gateway.BuiltinTool(
            name="builder_list_portal_packages",
            description=(
                "Gotowe paczki z portalu Calibrum (tylko podgląd z bufora, bez instalacji). Szukanie po nazwie (q), "
                "rodzaju (kind), literze, strony limit i offset. Pokazuje, czy paczka działa z tą wersją XBPM."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "q": text,
                    "kind": {"type": "string", "enum": list(mcp_gateway.portal.KINDS)},
                    "letter": {"type": "string", "description": "pierwsza litera nazwy"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                    "offset": {"type": "integer", "minimum": 0},
                },
            },
            handler=list_portal,
            read_only=True,
        ),
        "builder_install_agent_package": mcp_gateway.BuiltinTool(
            name="builder_install_agent_package",
            description=(
                "Tworzy agenta z paczki tematycznej (np. agent-google): skill z instrukcjami i serwerami MCP paczki "
                "oraz agenta z tym skillem. Serwery MCP paczki muszą być już zainstalowane "
                "(builder_install_mcp_package, poświadczenia podaje człowiek). Opcjonalnie name."
            ),
            input_schema={
                "type": "object",
                "properties": {"slug": text, "name": text},
                "required": ["slug"],
            },
            handler=install_agent_package,
        ),
        "builder_get_mcp_package": mcp_gateway.BuiltinTool(
            name="builder_get_mcp_package",
            description=(
                "Szczegóły pakietu MCP: transport, wymagane zmienne, rodzaj poświadczenia i przewodnik "
                "(kroki, pola, zakresy OAuth, typowe błędy)."
            ),
            input_schema=slug_only,
            handler=get_package,
            read_only=True,
        ),
        "builder_install_mcp_package": mcp_gateway.BuiltinTool(
            name="builder_install_mcp_package",
            description=(
                "Instaluje pakiet MCP po HTTP i wykrywa narzędzia. Poświadczenie z sejfu przez credential_id "
                "(builder_list_credentials). Pakiety stdio i z wymaganymi zmiennymi środowiskowymi instaluje człowiek. "
                "Serwer zostaje tylko po udanym wykryciu narzędzi."
            ),
            input_schema={
                "type": "object",
                "properties": {"slug": text, "credential_id": text, "name": text},
                "required": ["slug"],
            },
            handler=install,
        ),
        "builder_uninstall_mcp_package": mcp_gateway.BuiltinTool(
            name="builder_uninstall_mcp_package",
            description=(
                "Odinstalowuje pakiet MCP utworzony w tej rozmowie (usuwa jego serwery, poświadczenia zostają w sejfie)."
            ),
            input_schema=slug_only,
            handler=uninstall,
            destructive=True,
            describe=describe_uninstall,
        ),
        "builder_export_mcp_package": mcp_gateway.BuiltinTool(
            name="builder_export_mcp_package",
            description=(
                "Eksport pakietu MCP (abpm.mcp-package/1) bez sekretów. Bez slug: cały katalog (abpm.mcp-catalog/1)."
            ),
            input_schema={"type": "object", "properties": {"slug": text}},
            handler=export_package,
            read_only=True,
        ),
        "builder_import_mcp_package": mcp_gateway.BuiltinTool(
            name="builder_import_mcp_package",
            description=(
                "Import pliku pakietu albo katalogu MCP (text z eksportu). Domyślnie dry_run: podgląd (kolizje, zablokowane adresy). "
                "dry_run=false dodaje wpisy do katalogu, niczego nie instaluje."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "treść pliku JSON (file_text z eksportu)",
                    },
                    "document": {"type": "object"},
                    "dry_run": {"type": "boolean"},
                    "on_conflict": {"type": "string", "enum": ["skip", "rename"]},
                },
                "required": [],
            },
            handler=import_package,
        ),
        "builder_list_agent_packages": mcp_gateway.BuiltinTool(
            name="builder_list_agent_packages",
            description="Paczki agentów tematycznych (np. Agent Google): wymagane MCP, ich gotowość i instalacja.",
            input_schema={"type": "object", "properties": {}},
            handler=list_agent_packages,
            read_only=True,
        ),
        "builder_get_agent_package": mcp_gateway.BuiltinTool(
            name="builder_get_agent_package",
            description="Szczegóły paczki agenta: prompt, zasady, serwery MCP i brakujące transporty.",
            input_schema=slug_only,
            handler=get_agent_package,
            read_only=True,
        ),
    }

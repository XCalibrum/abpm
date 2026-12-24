# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzia agenta grupy „Biblioteka”: ``library_save``, ``library_search``, ``library_read``.

Działają w rozmowie i w kroku procesu z uprawnieniami osoby, w której imieniu pracuje agent (``Grant.user_id``):
zapis wymaga ``library.manage``, szukanie i odczyt ``library.view``. Agent widzi tylko pliki tej osoby
i udostępnione jej. Zapis bierze plik z katalogu roboczego przebiegu (``source_path``, tylko w jego obrębie) albo
tekst (``content``). Folder podaje się jako „A/B/C”, brakujące foldery powstają.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import DomainError
from modules import agents, audit, mcp_gateway
from modules.identity import Permission, Principal, User, folders, principal_for
from modules.library import service
from modules.runtime import AgentRun

GROUP = "library"
SAVE, SEARCH, READ = "library_save", "library_search", "library_read"
MAX_SAVES_PER_RUN = 50
MAX_TEXT = 1_000_000
READ_LIMIT = 50_000
SEARCH_LIMIT = 20


def tools_for(spec: agents.ResolvedAgentSpec) -> list[str]:
    return [SAVE, SEARCH, READ] if GROUP in spec.builtin_tools else []


def _safe_source(root: Path, rel: str) -> Path | None:
    """Plik z katalogu roboczego: bez wyjścia poza katalog (także dowiązaniem), bez ukrytych i załączników."""
    clean = rel.replace("\\", "/").strip().lstrip("/")
    parts = Path(clean).parts
    if not parts or any(p.startswith(".") or p == ".." for p in parts) or parts[0] == "attachments":
        return None
    path = (root / clean).resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


def builtins(
    sessionmaker: async_sessionmaker[AsyncSession], data_dir: Path, runs_dir: Path
) -> dict[str, mcp_gateway.BuiltinTool]:
    saved: Counter[str] = Counter()

    async def context(
        s: AsyncSession, grant: mcp_gateway.Grant, permission: Permission
    ) -> tuple[Principal | None, str]:
        """Osoba, w której imieniu działa agent, albo powód odmowy."""
        if not grant.agent_id or not grant.user_id:
            return None, "Biblioteka działa tylko w imieniu zalogowanej osoby."
        agent = await agents.get(s, grant.agent_id)
        spec = await agents.resolve(s, agents.AgentSpec.model_validate(agent.spec))
        if GROUP not in spec.builtin_tools:
            return None, "Ten agent nie ma włączonej Biblioteki."
        user = await s.get(User, grant.user_id)
        if user is None or not user.is_active:
            return None, "Konto, w imieniu którego działa agent, jest nieaktywne."
        principal = await principal_for(s, user)
        if not principal.can(permission):
            return None, "Ta osoba nie ma uprawnienia do Biblioteki."
        return principal, ""

    async def library_save(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        key = grant.run_id or grant.id
        if saved[key] >= MAX_SAVES_PER_RUN:
            return f"Limit {MAX_SAVES_PER_RUN} plików na jedno uruchomienie jest wykorzystany."
        content, source_path = args.get("content"), str(args.get("source_path") or "").strip()
        if (content is None) == (not source_path):
            return "Podaj dokładnie jedno: content (tekst pliku) albo source_path (plik z katalogu roboczego)."
        async with sessionmaker() as s:
            p, why = await context(s, grant, Permission.LIBRARY_MANAGE)
            if p is None:
                return why
            run = await s.get(AgentRun, grant.run_id) if grant.run_id else None
            if run is None:
                return "Nie znaleziono uruchomienia agenta."
            root = (runs_dir / run.workdir).resolve()
            tmp: Path | None = None
            if source_path:
                src = _safe_source(root, source_path)
                if src is None:
                    return "Nie ma takiego pliku w katalogu roboczym (podaj ścieżkę względną, bez ukrytych plików)."
                name = service.clean_name(str(args.get("name") or src.name))
            else:
                text = str(content)
                name = service.clean_name(str(args.get("name") or ""))
                if not name:
                    return "Podaj nazwę pliku (name), na przykład raport.md."
                if len(text.encode("utf-8")) > MAX_TEXT:
                    return "Tekst jest za długi. Zapisz go jako plik w katalogu roboczym i podaj source_path."
                tmp = service.store_dir(data_dir) / f".tmp-{grant.id}-{saved[key]}"
                await asyncio.to_thread(_write, tmp, text)
                src = tmp
            try:
                try:
                    folder = await folders.ensure_path(
                        s, p, "library", str(args.get("folder") or "")
                    )
                except DomainError as exc:
                    return f"Nie zapisano: {exc.message}"
                row = await service.add_file(
                    s,
                    data_dir,
                    src,
                    owner_id=p.user_id,
                    name=name,
                    source="tool",
                    run_id=run.id,
                    source_ref=run.conversation_id or run.context_ref or run.id,
                    agent_id=run.agent_id,
                    agent_name=(await agents.get(s, run.agent_id)).name,
                    origin_path=source_path,
                    folder_id=folder.id if folder else None,
                    dedupe=False,
                )
                if row is None:
                    limit_mb = (await service.max_bytes(s)) // (1024 * 1024)
                    return f"Nie zapisano: plik jest większy niż limit {limit_mb} MB."
                saved[key] += 1
                audit.record(
                    s,
                    action="library.agent_save",
                    actor_type=audit.ActorType.AGENT,
                    actor_id=grant.agent_id,
                    run_id=grant.run_id,
                    target_type="library_file",
                    target_id=row.id,
                    data={"on_behalf_of": p.user_id, "name": name[:120], "size": row.size},
                )
                await s.commit()
                where = await service.folder_path(s, row.folder_id)
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
        return f"Zapisano w Bibliotece: {where + '/' if where else ''}{name} (id {row.id}, {row.size} B)."

    async def library_search(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            p, why = await context(s, grant, Permission.LIBRARY_VIEW)
            if p is None:
                return why
            folder_id: str | None = None
            wanted = str(args.get("folder") or "").strip()
            if wanted:
                folder = await folders.find_path(s, p, "library", wanted)
                if folder is None:
                    return f"Nie ma folderu „{wanted}” w Bibliotece."
                folder_id = folder.id
            try:
                limit = max(1, min(int(args.get("limit") or 10), SEARCH_LIMIT))
            except (TypeError, ValueError):
                limit = 10
            rows, total = await service.search(
                s,
                p,
                q=str(args.get("query") or "")[:100],
                scope="all",
                folder_id=folder_id,
                limit=limit,
            )
            if not rows:
                return "Nie znaleziono plików w Bibliotece."
            lines = []
            for r in rows:
                where = await service.folder_path(s, r.folder_id)
                lines.append(
                    f"- {where + '/' if where else ''}{r.name} | id {r.id} | {r.size} B | "
                    f"{r.created_at:%Y-%m-%d} | {r.agent_name or r.source}"
                )
        more = f"\n(Pokazano {len(rows)} z {total}.)" if total > len(rows) else ""
        return "\n".join(lines) + more

    async def library_read(grant: mcp_gateway.Grant, args: dict[str, Any]) -> Any:
        async with sessionmaker() as s:
            p, why = await context(s, grant, Permission.LIBRARY_VIEW)
            if p is None:
                return why
            try:
                row = await service.get(s, p, str(args.get("id") or ""))
            except DomainError:
                return "Nie ma takiego pliku w Twojej Bibliotece."
            if not service.is_text(row.name):
                return f"Plik „{row.name}” ({row.media_type}, {row.size} B) nie jest tekstowy. Nie da się go odczytać tutaj."
            text, cut = await asyncio.to_thread(
                service.read_text, service.stored_path(data_dir, row.id)
            )
        text = text[:READ_LIMIT]
        return text + ("\n[…ucięto…]" if cut or len(text) >= READ_LIMIT else "")

    def tool(
        name: str,
        description: str,
        props: dict[str, Any],
        required: list[str],
        handler: Any,
        ro: bool,
    ) -> mcp_gateway.BuiltinTool:
        return mcp_gateway.BuiltinTool(
            name=name,
            description=description,
            input_schema={"type": "object", "properties": props, "required": required},
            handler=handler,
            read_only=ro,
        )

    return {
        SAVE: tool(
            SAVE,
            "Zapisuje plik w Bibliotece osoby, dla której pracujesz, żeby mogła go znaleźć po tygodniach. Podaj albo "
            "content (tekst pliku) i name, albo source_path (plik z Twojego katalogu roboczego). Folder (folder) "
            "podaj jako A/B/C, brakujące foldery powstaną. Zapisuj tylko to, o co poprosiła osoba albo proces.",
            {
                "name": {"type": "string", "description": "Nazwa pliku, np. raport.md"},
                "content": {"type": "string", "description": "Tekst pliku"},
                "source_path": {
                    "type": "string",
                    "description": "Ścieżka pliku w katalogu roboczym",
                },
                "folder": {
                    "type": "string",
                    "description": "Folder w Bibliotece, np. Raporty/2026/Grudzień",
                },
            },
            [],
            library_save,
            False,
        ),
        SEARCH: tool(
            SEARCH,
            "Szuka plików w Bibliotece osoby, dla której pracujesz (jej własnych i udostępnionych jej), po nazwie. "
            "Zwraca nazwę z folderem i identyfikator do library_read.",
            {
                "query": {"type": "string", "description": "Fragment nazwy pliku albo agenta"},
                "folder": {"type": "string", "description": "Ogranicz do folderu A/B/C"},
                "limit": {"type": "integer", "description": "Ile wyników (do 20)"},
            },
            [],
            library_search,
            True,
        ),
        READ: tool(
            READ,
            "Odczytuje treść tekstowego pliku z Biblioteki (do 50 000 znaków). Plików binarnych nie odczytuje.",
            {"id": {"type": "string", "description": "Identyfikator pliku z library_search"}},
            ["id"],
            library_read,
            True,
        ),
    }


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")

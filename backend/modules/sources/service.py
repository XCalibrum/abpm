# SPDX-License-Identifier: LicenseRef-ABPM
"""Pozycje źródła, synchronizacja, sprawdzanie zmian w tle i wyszukiwanie."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse
from urllib.request import url2pathname

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from app.core.errors import Conflict, DomainError, Issue, NotFound, ValidationFailed
from app.core.locks import cluster_lock
from app.core.outbound import HttpFactory
from modules import agents, audit
from modules.identity import Principal
from modules.sources import classify, index, relations
from modules.sources.connectors import (
    FACTORIES,
    Connector,
    DocRef,
    Env,
    McpCall,
    McpTools,
    Source,
    SourceError,
    UrlConnector,
)
from modules.sources.mcp import Completer, McpConnector, build_recipe
from modules.sources.models import (
    KnowledgeRelation,
    KnowledgeRestrictedRun,
    KnowledgeUse,
    SourceChunk,
    SourceDocument,
    SourceItem,
    SourceSection,
)
from modules.sources.uploads import FILES_REF, FilesConnector

log = logging.getLogger("abpm.sources")

Embedder = Callable[[list[str]], Awaitable[tuple[list[list[float]] | None, str]]]
ModelName = Callable[[], Awaitable[str]]
#: przebieg i te, których treść on zna (rodzice, wcześniejsze tury rozmowy) — wstrzykiwane w ``app/wiring.py``
Lineage = Callable[[str], Awaitable[list[str]]]

DEFAULT_CHECK_MINUTES = 60
TICK_SECONDS = 30
ITEMS_PER_TICK = 20
CLASSIFY_PER_SYNC = 40
CLASSIFY_PER_TICK = 10
EMBED_BATCH = 16
EMBED_PER_TICK = 160
MAX_ITEMS = 500

#: rodzaje, w których jedyna pozycja wynika z definicji źródła
IMPLICIT_KINDS = ("text", "dir", "url", "files")
#: rodzaje, w których można dodawać pozycje ręcznie
LINK_KINDS = ("url", "dir")
#: rodzaje, w których pozycje wkleja się jako adresy
URL_KINDS = ("url",)


def check_minutes(config: dict[str, Any]) -> int:
    return int(config.get("check_minutes") or DEFAULT_CHECK_MINUTES)


def is_system(knowledge: agents.LibraryKnowledge) -> bool:
    """Adres wskazuje cały system (przez MCP), a nie pojedynczą stronę."""
    config = knowledge.config or {}
    return knowledge.kind == "url" and bool(config.get("mcp_server_id"))


def as_source(item: agents.LibraryKnowledge) -> Source:
    return Source(
        id=item.id,
        kind=item.kind,
        title=item.title,
        value=item.value,
        credential_id=item.credential_id,
        config=dict(item.config or {}),
    )


def item_out(item: SourceItem, documents: int = 0) -> dict[str, Any]:
    return {
        "id": item.id,
        "ref": "" if item.implicit and item.ref in ("text", FILES_REF) else item.ref,
        "include_children": item.include_children,
        "implicit": item.implicit,
        "trail": item.trail or [],
        "title": item.title,
        "status": item.status,
        "error": item.error,
        "documents": documents,
        "remote_updated_at": item.remote_updated_at,
        "remote_author": item.remote_author,
        "checked_at": item.checked_at.isoformat() if item.checked_at else None,
        "next_check_at": item.next_check_at.isoformat() if item.next_check_at else None,
    }


class SourceIndex:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        http: HttpFactory,
        credential_headers: Callable[[str], Awaitable[dict[str, str]]],
        embed: Embedder | None = None,
        model_name: ModelName | None = None,
        mcp: tuple[McpTools, McpCall] | None = None,
        complete: Completer | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.env = Env(http, credential_headers, *(mcp or (None, None)))
        #: model dla agenta systemowego (przepisy MCP, kategorie)
        self.complete = complete
        self.embed = embed
        self.model_name = model_name
        self.factories = {
            **FACTORIES,
            "url": self._address,
            "files": self._files,
        }
        self.last_embed_error: str | None = None
        #: wstrzykiwane w ``app/wiring.py``
        self.lineage: Lineage | None = None
        self._locks: dict[str, asyncio.Lock] = {}

    def _files(self, source: Source, env: Env) -> Connector:
        return FilesConnector(source, self.sessionmaker)

    def _address(self, source: Source, env: Env) -> Connector:
        """Adres: przez serwer MCP albo jako zwykła strona."""
        if source.config.get("mcp_server_id"):
            return McpConnector(source, env, self.complete, self.save_recipe)
        return UrlConnector(source, env)

    async def save_recipe(self, knowledge_id: str, recipe: dict[str, Any]) -> None:
        async with self.sessionmaker() as s:
            knowledge = await agents.get_knowledge(s, knowledge_id)
            knowledge.config = {**(knowledge.config or {}), "recipe": recipe}
            audit.record(
                s,
                action="knowledge.recipe",
                actor_type=audit.ActorType.SYSTEM,
                target_type="knowledge",
                target_id=knowledge_id,
                data={"tools": sorted({v["tool"] for v in recipe.values() if "tool" in v})},
            )
            await s.commit()

    async def prepare_recipe(self, source: Source, link: str) -> dict[str, Any]:
        """Agent systemowy układa przepis na podanym linku; zwraca przepis z próbką treści."""
        if not source.config.get("mcp_server_id"):
            raise ValidationFailed(
                "To źródło nie korzysta z serwera MCP.",
                [Issue("sources.mcp", "Wybierz serwer MCP w źródle.", "config.mcp_server_id")],
            )
        if self.complete is None:
            raise SourceError("Brak modelu dla agenta systemowego.")
        made, sample = await build_recipe(self.env, source, link, self.complete)
        # przeglądanie zostaje, pobieranie i wykrywanie zmian bierzemy z nowej próby
        old = source.config.get("recipe") or {}
        recipe = {k: v for k, v in old.items() if k in ("roots", "top", "children")} | made
        await self.save_recipe(source.id, recipe)
        return {
            "recipe": recipe,
            "sample": {
                "title": sample.title,
                "text": sample.text[:1500],
                "version": sample.version,
                "updated_at": sample.updated_at,
            },
        }

    def supports(self, kind: str) -> bool:
        return kind in self.factories

    def connector(self, source: Source) -> Connector:
        factory = self.factories.get(source.kind)
        if factory is None:
            raise SourceError("Ten rodzaj źródła nie jest jeszcze indeksowany.")
        return factory(source, self.env)

    # --- pozycje -----------------------------------------------------------------------------

    async def ensure_items(self, s: AsyncSession, knowledge: agents.LibraryKnowledge) -> None:
        """Tekst, katalog i adres mają pozycję wynikającą z definicji źródła.

        W katalogu wybór podkatalogów albo plików zastępuje pozycję „cały katalog”.
        """
        wanted = None
        if knowledge.kind in IMPLICIT_KINDS and self.supports(knowledge.kind):
            wanted = (
                knowledge.kind
                if knowledge.kind in ("text", FILES_REF)
                else knowledge.value.strip()[:2000]
            )
        rows = list(
            await s.scalars(select(SourceItem).where(SourceItem.knowledge_id == knowledge.id))
        )
        if is_system(knowledge) or (knowledge.kind == "dir" and any(not r.implicit for r in rows)):
            wanted = None
        for row in rows:
            if row.implicit and row.ref != wanted:
                await self._drop_item(s, row)
        if wanted is None or any(r.ref == wanted for r in rows):
            return
        s.add(SourceItem(knowledge_id=knowledge.id, ref=wanted, implicit=True))
        await s.flush()

    async def list_items(
        self, s: AsyncSession, knowledge: agents.LibraryKnowledge
    ) -> list[dict[str, Any]]:
        await self.ensure_items(s, knowledge)
        counts = {
            item_id: n
            for item_id, n in await s.execute(
                select(SourceDocument.item_id, func.count())
                .where(SourceDocument.knowledge_id == knowledge.id)
                .group_by(SourceDocument.item_id)
            )
        }
        rows = await s.scalars(
            select(SourceItem)
            .where(SourceItem.knowledge_id == knowledge.id)
            .order_by(SourceItem.created_at, SourceItem.id)
        )
        return [item_out(r, counts.get(r.id, 0)) for r in rows]

    async def add_items(
        self,
        s: AsyncSession,
        actor: Principal,
        knowledge: agents.LibraryKnowledge,
        refs: list[str],
        include_children: bool,
        trails: dict[str, list[str]] | None = None,
    ) -> list[SourceItem]:
        """Dodaje linki. Duplikaty są pomijane, niepoprawne odrzucają całość z podaniem przyczyny."""
        if knowledge.kind not in LINK_KINDS or not self.supports(knowledge.kind):
            raise ValidationFailed(
                "Do tego źródła nie dodaje się linków.",
                [Issue("sources.kind", "Rodzaj źródła nie przyjmuje linków.", "refs")],
            )
        clean = list(dict.fromkeys(r.strip() for r in refs if r.strip()))
        connector = self.connector(as_source(knowledge))
        check = getattr(connector, "check_ref", None)
        issues = []
        for i, ref in enumerate(clean):
            problem = "Link jest za długi." if len(ref) > 2000 else None
            if (
                problem is None
                and knowledge.kind in URL_KINDS
                and not (knowledge.config or {}).get("mcp_server_id")
                and not ref.startswith(("http://", "https://"))
            ):
                problem = "Link musi zaczynać się od http:// lub https://."
            if problem is None and check is not None:
                problem = check(ref)
            if problem:
                issues.append(Issue("sources.ref", f"{ref[:80]}: {problem}", f"refs.{i}"))
        if issues or not clean:
            raise ValidationFailed(
                "Popraw listę linków.",
                issues or [Issue("sources.ref", "Podaj co najmniej jeden link.", "refs")],
            )
        await self.ensure_items(s, knowledge)
        existing = set(
            await s.scalars(select(SourceItem.ref).where(SourceItem.knowledge_id == knowledge.id))
        )
        new = [r for r in clean if r not in existing]
        if len(existing) + len(new) > MAX_ITEMS:
            raise Conflict("sources.too_many", f"Źródło może mieć najwyżej {MAX_ITEMS} pozycji.")
        rows = [
            SourceItem(
                knowledge_id=knowledge.id,
                ref=r,
                include_children=include_children,
                trail=[x[:2000] for x in (trails or {}).get(r, [])[:20]],
                title=r[:500] if knowledge.kind == "dir" else "",
            )
            for r in new
        ]
        s.add_all(rows)
        await s.flush()
        await self.ensure_items(s, knowledge)
        if rows:
            audit.record(
                s,
                action="knowledge.items_add",
                actor_type=audit.ActorType.USER,
                actor_id=actor.user_id,
                target_type="knowledge",
                target_id=knowledge.id,
                data={"refs": new[:20], "count": len(new), "include_children": include_children},
            )
        return rows

    def automatic(self, knowledge: agents.LibraryKnowledge) -> bool:
        """Czy źródło odświeża się samo."""
        if not self.supports(knowledge.kind):
            return False
        return bool(getattr(self.connector(as_source(knowledge)), "automatic", True))

    async def request_refresh(
        self, s: AsyncSession, knowledge_id: str, item_ids: list[str] | None
    ) -> int:
        """Zleca ponowne pobranie pracy w tle (bez czekania na wynik)."""
        rows = list(
            await s.scalars(select(SourceItem).where(SourceItem.knowledge_id == knowledge_id))
        )
        picked = [r for r in rows if not item_ids or r.id in item_ids]
        for row in picked:
            row.checked_at, row.next_check_at = None, None
        return len(picked)

    def browsable(self, knowledge: agents.LibraryKnowledge) -> bool:
        """Czy źródło da się przeglądać."""
        if not self.supports(knowledge.kind):
            return False
        return hasattr(self.connector(as_source(knowledge)), "browse")

    async def browse(
        self, s: AsyncSession, knowledge: agents.LibraryKnowledge, ref: str
    ) -> list[dict[str, Any]]:
        """Jeden poziom źródła do wyboru, z oznaczeniem pozycji już dodanych."""
        if not self.browsable(knowledge):
            raise ValidationFailed(
                "Tego źródła nie da się przeglądać.",
                [Issue("sources.browse", "Dodaj linki ręcznie.", "ref")],
            )
        connector = self.connector(as_source(knowledge))
        key_of = getattr(connector, "key_of", lambda value: value)
        added = {
            key_of(r)
            for r in await s.scalars(
                select(SourceItem.ref).where(
                    SourceItem.knowledge_id == knowledge.id, SourceItem.implicit.is_(False)
                )
            )
        }
        nodes = await connector.browse(ref)  # type: ignore[attr-defined]
        return [{**asdict(n), "added": key_of(n.ref) in added} for n in nodes]

    async def get_item(self, s: AsyncSession, knowledge_id: str, item_id: str) -> SourceItem:
        row = await s.get(SourceItem, item_id)
        if row is None or row.knowledge_id != knowledge_id:
            raise NotFound("pozycja źródła", item_id)
        return row

    async def _drop_item(self, s: AsyncSession, row: SourceItem) -> None:
        ids = list(
            await s.scalars(select(SourceDocument.id).where(SourceDocument.item_id == row.id))
        )
        await index.delete_documents(s, ids)
        await s.delete(row)
        await s.flush()

    async def remove_item(
        self, s: AsyncSession, actor: Principal, knowledge_id: str, item_id: str
    ) -> None:
        row = await self.get_item(s, knowledge_id, item_id)
        if row.implicit:
            raise Conflict("sources.implicit", "Ta pozycja wynika z definicji źródła.")
        audit.record(
            s,
            action="knowledge.item_remove",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="knowledge",
            target_id=knowledge_id,
            data={"ref": row.ref},
        )
        await self._drop_item(s, row)

    # --- synchronizacja ----------------------------------------------------------------------

    async def sync_item(self, item_id: str, *, force: bool = False) -> None:
        """Pobiera zmiany jednej pozycji. Błąd zostaje na pozycji, nie przerywa pracy.

        ``force`` (przycisk człowieka) czyta od nowa także to, czego nie da się tanio porównać.
        """
        lock = self._locks.setdefault(item_id, asyncio.Lock())
        async with lock, cluster_lock(self.sessionmaker, f"source-sync:{item_id}"):
            try:
                await self._sync(item_id, force)
            except SourceError as exc:
                await self._failed(item_id, exc.message, exc.status)
            except DomainError as exc:
                await self._failed(item_id, exc.message, "error")
            except Exception:
                log.exception("Synchronizacja pozycji %s zawiodła", item_id)
                await self._failed(item_id, "Nieoczekiwany błąd synchronizacji.", "error")

    async def _failed(self, item_id: str, message: str, status: str) -> None:
        async with self.sessionmaker() as s:
            row = await s.get(SourceItem, item_id)
            if row is None:
                return
            if status in ("gone", "restricted"):
                ids = list(
                    await s.scalars(
                        select(SourceDocument.id).where(SourceDocument.item_id == item_id)
                    )
                )
                await index.delete_documents(s, ids)
            knowledge = await s.get(agents.LibraryKnowledge, row.knowledge_id)
            row.status, row.error = status, message[:1000]
            row.checked_at = utcnow()
            minutes = check_minutes(knowledge.config or {}) if knowledge else DEFAULT_CHECK_MINUTES
            row.next_check_at = utcnow() + timedelta(minutes=minutes)
            await s.commit()

    async def _sync(self, item_id: str, force: bool) -> None:
        async with self.sessionmaker() as s:
            row = await s.get(SourceItem, item_id)
            if row is None:
                return
            knowledge = await s.get(agents.LibraryKnowledge, row.knowledge_id)
            if knowledge is None:
                return
            source = as_source(knowledge)
            ref, children = row.ref, row.include_children
            succeeded = row.checked_at if row.status == "ok" else None
            known = {
                ext: version
                for ext, version in await s.execute(
                    select(SourceDocument.external_id, SourceDocument.version).where(
                        SourceDocument.item_id == item_id
                    )
                )
            }
        started = utcnow()
        connector = self.connector(source)
        if isinstance(connector, McpConnector):
            connector.since, connector.known, connector.force = succeeded, known, force
        # tekst źródła może się zmienić bez zmiany wersji, więc zawsze czytamy go od nowa
        refs: list[DocRef] = await connector.list(ref, children)
        problems: list[str] = []
        restricted = 0
        root: tuple[str, str | None, str | None] | None = None
        keep = {r.external_id for r in refs}
        for position, doc_ref in enumerate(refs):
            external = doc_ref.external_id
            if doc_ref.version is not None and known.get(external) == doc_ref.version:
                continue
            try:
                doc = await connector.fetch(doc_ref)
            except SourceError as exc:
                if exc.status in ("gone", "restricted"):
                    keep.discard(external)
                    restricted += exc.status == "restricted"
                if len(refs) == 1:
                    raise
                if exc.status != "restricted":
                    problems.append(exc.message)
                continue
            async with self.sessionmaker() as s:
                await index.write_document(s, source.id, item_id, doc)
                await s.commit()
            if position == 0 and source.kind not in ("dir", "files"):
                root = (doc.title, doc.updated_at, doc.author)
        async with self.sessionmaker() as s:
            row = await s.get(SourceItem, item_id)
            if row is None:
                return
            stale = list(
                await s.scalars(
                    select(SourceDocument.id).where(
                        SourceDocument.item_id == item_id,
                        SourceDocument.external_id.not_in(list(keep)),
                    )
                )
            )
            await index.delete_documents(s, stale)
            if root:
                row.title = root[0][:500]
                row.remote_updated_at = (root[1] or "")[:40] or None
                row.remote_author = (root[2] or "")[:200] or None
            notes = list(dict.fromkeys(problems))[:3]
            if notice := getattr(connector, "notice", ""):
                notes.insert(0, notice)
            if restricted:
                notes.append(f"Pominięte strony z ograniczeniami: {restricted}.")
            row.status = "error" if problems else "ok"
            row.error = " ".join(notes)[:1000] or None
            row.checked_at = started
            row.next_check_at = utcnow() + timedelta(minutes=check_minutes(source.config))
            await s.commit()
        try:
            await self.classify_item(item_id, source)
        except DomainError as exc:  # np. limit tokenów: treść jest pobrana, brakuje tylko kategorii
            await self._note(item_id, f"Bez kategorii: {exc.message}")

    async def _note(self, item_id: str, text: str) -> None:
        """Uwaga na pozycji, której treść jest aktualna (stan pozycji się nie zmienia)."""
        async with self.sessionmaker() as s:
            row = await s.get(SourceItem, item_id)
            if row is not None:
                row.error = " ".join(x for x in (row.error, text) if x)[:1000]
                await s.commit()

    async def classify_item(self, item_id: str, source: Source) -> None:
        """Kategorie dla nowych i zmienionych dokumentów pozycji (i po zmianie wymiarów źródła)."""
        dimensions = source.config.get("categories") or []
        if not dimensions:
            return
        wanted = classify.signature(dimensions)
        async with self.sessionmaker() as s:
            pending = [
                d.id
                for d in await s.scalars(
                    select(SourceDocument).where(SourceDocument.item_id == item_id)
                )
                if d.categories.get(classify.DONE) != wanted
            ]
        asked = 0
        for document_id in pending:
            async with self.sessionmaker() as s:
                document = await s.get(SourceDocument, document_id)
                if document is None:
                    continue
                used = await classify.classify_document(
                    s, document, dimensions, self.complete if asked < CLASSIFY_PER_SYNC else None
                )
                if asked >= CLASSIFY_PER_SYNC:
                    # limit wywołań wyczerpany: reszta przy następnym sprawdzeniu
                    document.categories = {
                        k: v for k, v in document.categories.items() if k != classify.DONE
                    }
                asked += used
                await s.commit()

    async def unclassified(
        self, s: AsyncSession, knowledge_id: str, dimensions: list[dict[str, Any]]
    ) -> list[str]:
        """Dokumenty, które nie mają jeszcze kategorii wg obecnej definicji."""
        if not dimensions:
            return []
        wanted = classify.signature(dimensions)
        rows = await s.execute(
            select(SourceDocument.id, SourceDocument.categories).where(
                SourceDocument.knowledge_id == knowledge_id
            )
        )
        return [i for i, categories in rows if categories.get(classify.DONE) != wanted]

    async def reclassify(self, limit: int = CLASSIFY_PER_TICK) -> int:
        """Po zmianie kategorii opisuje dokumenty od nowa, bez pobierania ich ze źródła."""
        async with self.sessionmaker() as s:
            pending: list[tuple[str, list[dict[str, Any]]]] = []
            for knowledge in list(await s.scalars(select(agents.LibraryKnowledge))):
                dimensions = (knowledge.config or {}).get("categories") or []
                ids = await self.unclassified(s, knowledge.id, dimensions)
                pending += [(i, dimensions) for i in ids[: limit - len(pending)]]
        done = 0
        for document_id, dimensions in pending:
            try:
                async with self.sessionmaker() as s:
                    document = await s.get(SourceDocument, document_id)
                    if document is None:
                        continue
                    await classify.classify_document(s, document, dimensions, self.complete)
                    await s.commit()
                done += 1
            except DomainError as exc:  # np. limit tokenów: wrócimy w następnym przebiegu
                log.warning("Kategoryzacja dokumentu %s odłożona: %s", document_id, exc.message)
                break
            except Exception:  # model nie odpowiada: spróbujemy w następnym przebiegu
                log.exception("Kategoryzacja dokumentu %s zawiodła", document_id)
                break
        return done

    async def set_categories(
        self,
        s: AsyncSession,
        actor: Principal,
        document: SourceDocument,
        section_id: str | None,
        categories: dict[str, str | list[str]],
    ) -> None:
        """Poprawka człowieka; kolejne przebiegi jej nie nadpisują."""
        values: dict[str, Any] = {
            k[:32]: [x[:80] for x in v[:30]] if isinstance(v, list) else v[:80]
            for k, v in categories.items()
            if v and not k.startswith("_")
        }
        if section_id is None:
            done = document.categories.get(classify.DONE)
            document.categories = {
                **values,
                classify.MANUAL: True,
                **({classify.DONE: done} if done else {}),
            }
        else:
            section = await s.get(SourceSection, section_id)
            if section is None or section.document_id != document.id:
                raise NotFound("sekcja", section_id)
            section.categories, section.manual = values, True
        audit.record(
            s,
            action="knowledge.categories",
            actor_type=audit.ActorType.USER,
            actor_id=actor.user_id,
            target_type="knowledge",
            target_id=document.knowledge_id,
            data={"document": document.title, "categories": values},
        )

    async def due_items(self, limit: int = ITEMS_PER_TICK) -> list[str]:
        """Pozycje do sprawdzenia: po terminie, nowe albo po zmianie definicji źródła."""
        async with self.sessionmaker() as s:
            sources = list(await s.scalars(select(agents.LibraryKnowledge)))
            for knowledge in sources:
                await self.ensure_items(s, knowledge)
            orphans = list(
                await s.scalars(
                    select(SourceItem).where(
                        SourceItem.knowledge_id.not_in([k.id for k in sources])
                    )
                )
            )
            for row in orphans:
                await self._drop_item(s, row)
            await s.commit()
            changed = {k.id: k.updated_at for k in sources}
            now = utcnow()
            due: list[tuple[Any, str]] = []
            manual = {k.id for k in sources if not self.automatic(k)}
            for row in await s.scalars(select(SourceItem)):
                # bez wykrywania zmian pobieramy tylko to, co nowe albo zlecone przez człowieka
                if row.knowledge_id in manual and row.checked_at is not None:
                    continue
                edited = row.checked_at is not None and changed[row.knowledge_id] > row.checked_at
                if row.next_check_at is None or row.next_check_at <= now or edited:
                    due.append((row.checked_at or row.created_at, row.id))
        return [item_id for _, item_id in sorted(due)[:limit]]

    async def refresh_vectors(self, limit: int = EMBED_PER_TICK) -> int:
        """Liczy brakujące wektory (nowe fragmenty i fragmenty z innego modelu)."""
        if self.embed is None or self.model_name is None:
            return 0
        try:
            current = (await self.model_name()).strip()
            if not current:
                return 0
            async with self.sessionmaker() as s:
                rows = (
                    await s.execute(
                        select(SourceChunk.id, SourceChunk.text)
                        .where(SourceChunk.model != current)
                        .limit(limit)
                    )
                ).all()
            done = 0
            for start in range(0, len(rows), EMBED_BATCH):
                batch = rows[start : start + EMBED_BATCH]
                vectors, model = await self.embed([r[1] for r in batch])
                if not vectors:
                    break
                async with self.sessionmaker() as s:
                    for (chunk_id, _), vector in zip(batch, vectors, strict=True):
                        chunk = await s.get(SourceChunk, chunk_id)
                        if chunk is not None:
                            chunk.vector, chunk.model = index.pack(vector), model
                            done += 1
                    await s.commit()
            self.last_embed_error = None
            return done
        except Exception as exc:  # serwer osadzeń nie odpowiada: wyszukiwanie tekstowe działa dalej
            self.last_embed_error = str(exc)[:300] or exc.__class__.__name__
            return 0

    async def tick(self) -> None:
        for item_id in await self.due_items():
            await self.sync_item(item_id)
        await self.reclassify()
        await self.refresh_vectors()
        await self.embed_relations()

    async def embed_relations(
        self, limit: int = EMBED_PER_TICK, ids: list[str] | None = None
    ) -> int:
        """Liczy brakujące wektory powiązań (nowe, zmienione i z innego modelu). Bez modelu nic nie robi."""
        if self.embed is None or self.model_name is None:
            return 0
        try:
            current = (await self.model_name()).strip()
            if not current:
                return 0
            async with self.sessionmaker() as s:
                stmt = select(KnowledgeRelation).where(KnowledgeRelation.model != current)
                if ids is not None:
                    stmt = stmt.where(KnowledgeRelation.id.in_(ids))
                rows = [
                    (r.id, r.updated_at, relations.embedding_text(r))
                    for r in await s.scalars(stmt.limit(limit))
                ]
            done = 0
            for start in range(0, len(rows), EMBED_BATCH):
                batch = rows[start : start + EMBED_BATCH]
                vectors, model = await self.embed([r[2] for r in batch])
                if not vectors:
                    break
                async with self.sessionmaker() as s:
                    for (relation_id, changed, _), vector in zip(batch, vectors, strict=True):
                        # zmieniony w międzyczasie zostaje do następnego przebiegu
                        await s.execute(
                            update(KnowledgeRelation)
                            .where(
                                KnowledgeRelation.id == relation_id,
                                KnowledgeRelation.updated_at == changed,
                            )
                            .values(vector=index.pack(vector), model=model, updated_at=changed)
                        )
                        done += 1
                    await s.commit()
            return done
        except (
            Exception
        ) as exc:  # serwer osadzeń nie odpowiada: wyszukiwanie po słowach działa dalej
            self.last_embed_error = str(exc)[:300] or exc.__class__.__name__
            return 0

    async def find_relations(
        self,
        s: AsyncSession,
        scopes: list[index.Scope],
        viewer: index.Viewer,
        *,
        query: str = "",
        kind: str = "",
        document_ref: str | None = None,
        limit: int = 25,
        offset: int = 0,
        hidden: bool = False,
    ) -> tuple[list[relations.Found], int]:
        """``relations.find`` z wyszukiwaniem po znaczeniu dla opisów. Sam numer czy adres szuka się dosłownie."""
        vector, model = None, ""
        if scopes and self.embed is not None and len(query.split()) > 1:
            try:
                vectors, model = await self.embed([query.strip()[:500]])
                vector = index.pack(vectors[0]) if vectors else None
            except Exception as exc:
                self.last_embed_error = str(exc)[:300] or exc.__class__.__name__
        return await relations.find(
            s,
            scopes,
            viewer,
            query=query,
            kind=kind,
            document_ref=document_ref,
            vector=vector,
            model=model,
            limit=limit,
            offset=offset,
            hidden=hidden,
        )

    async def loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("Sprawdzanie źródeł wiedzy zawiodło")
            await asyncio.sleep(TICK_SECONDS)

    # --- odczyt ------------------------------------------------------------------------------

    async def scopes(self, s: AsyncSession, knowledge_ids: list[str]) -> list[index.Scope]:
        if not knowledge_ids:
            return []
        rows = await s.scalars(
            select(agents.LibraryKnowledge).where(agents.LibraryKnowledge.id.in_(knowledge_ids))
        )
        return [
            index.Scope(
                k.id,
                k.title,
                k.owner_id,
                dict((k.config or {}).get("audience") or {}),
                classify.hidden_values((k.config or {}).get("categories") or []),
            )
            for k in rows
        ]

    async def search(
        self,
        s: AsyncSession,
        knowledge_ids: list[str],
        queries: list[str],
        *,
        viewer: index.Viewer | None,
        limit: int = 8,
        filters: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        queries = [q.strip()[:500] for q in queries if q.strip()][:5]
        if not queries:
            return []
        vectors: list[list[float]] | None = None
        model = ""
        if self.embed is not None:
            try:
                vectors, model = await self.embed(queries)
            except Exception as exc:
                self.last_embed_error = str(exc)[:300] or exc.__class__.__name__
        return await index.search(
            s,
            await self.scopes(s, knowledge_ids),
            queries,
            viewer=viewer,
            vectors=vectors,
            model=model,
            limit=max(1, min(limit, 20)),
            filters=filters,
        )

    async def documents(
        self,
        s: AsyncSession,
        knowledge: agents.LibraryKnowledge,
        viewer: index.Viewer | None,
        q: str = "",
        limit: int = 50,
        offset: int = 0,
        category: str = "",
    ) -> tuple[list[dict[str, Any]], int, list[dict[str, Any]]]:
        """Strona dokumentów oraz liczniki kategorii. ``category`` to ``klucz:wartość``."""
        stmt = select(SourceDocument).where(SourceDocument.knowledge_id == knowledge.id)
        if q.strip():
            stmt = stmt.where(func.lower(SourceDocument.title).contains(q.strip().lower()))
        rows = list(await s.scalars(stmt.order_by(func.lower(SourceDocument.title))))
        audience = dict((knowledge.config or {}).get("audience") or {})
        allowed = [
            d for d in rows if index.allowed(d.audience or audience, viewer, knowledge.owner_id)
        ]
        # strona pobrana przez kilka pozycji jest na liście raz
        visible = list({d.external_id: d for d in allowed}.values())
        dimensions = (knowledge.config or {}).get("categories") or []
        found = await self._categories_of(s, knowledge.id, visible)
        counts = Counter(
            (key, value) for d in visible for key, values in found[d.id].items() for value in values
        )
        hidden = classify.hidden_values(dimensions)
        facets = [
            {"key": d["key"], "label": d["label"], "value": value, "count": count}
            for d in dimensions
            for (key, value), count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))
            if key == d["key"] and value not in hidden[key]
        ]
        if category:
            key, _, value = category.partition(":")
            visible = [d for d in visible if value in found[d.id].get(key, [])]
        page = visible[offset : offset + limit]
        return [{**document_out(d), "categories": found[d.id]} for d in page], len(visible), facets

    async def _categories_of(
        self, s: AsyncSession, knowledge_id: str, documents: list[SourceDocument]
    ) -> dict[str, dict[str, list[str]]]:
        """Kategorie dokumentu razem z kategoriami jego sekcji."""
        found: dict[str, dict[str, dict[str, None]]] = {d.id: {} for d in documents}

        def add(document_id: str, categories: dict[str, Any]) -> None:
            for key, value in classify.public(categories).items():
                found[document_id].setdefault(key, {}).update(
                    dict.fromkeys(classify.values_of(value))
                )

        for d in documents:
            add(d.id, d.categories)
        rows = await s.execute(
            select(SourceSection.document_id, SourceSection.categories)
            .join(SourceDocument, SourceDocument.id == SourceSection.document_id)
            .where(SourceDocument.knowledge_id == knowledge_id)
            .order_by(SourceSection.ordinal)
        )
        for document_id, categories in rows:
            if document_id in found:
                add(document_id, categories)
        return {i: {k: list(v) for k, v in keys.items()} for i, keys in found.items()}

    async def document(
        self,
        s: AsyncSession,
        knowledge_ids: list[str],
        document_id: str,
        viewer: index.Viewer | None,
    ) -> tuple[SourceDocument, list[SourceSection]]:
        """Dokument z sekcjami; spoza zakresu lub odbiorców wygląda jak nieistniejący."""
        row = await s.get(SourceDocument, document_id)
        scopes = {k.id: k for k in await self.scopes(s, knowledge_ids)}
        if row is None or row.knowledge_id not in scopes:
            raise NotFound("dokument", document_id)
        scope = scopes[row.knowledge_id]
        if not index.allowed(row.audience or scope.audience, viewer, scope.owner_id):
            raise NotFound("dokument", document_id)
        sections = await s.scalars(
            select(SourceSection)
            .where(SourceSection.document_id == row.id)
            .order_by(SourceSection.ordinal)
        )
        return row, list(sections)

    async def record_use(self, run_id: str, used: list[tuple[str, str]], read: bool) -> None:
        """Zapisuje, których dokumentów (źródło, identyfikator u źródła) przebieg użył. Błąd nie psuje narzędzia."""
        try:
            async with self.sessionmaker() as s:
                for knowledge_id, ref in dict.fromkeys(used):
                    key = (run_id, knowledge_id, ref)
                    if row := await s.get(KnowledgeUse, key):
                        row.read = row.read or read
                    else:
                        s.add(
                            KnowledgeUse(
                                run_id=run_id,
                                knowledge_id=knowledge_id,
                                document_ref=ref,
                                read=read,
                            )
                        )
                await s.commit()
        except SQLAlchemyError:  # np. dwa równoległe odczyty tego samego dokumentu
            log.warning("Nie zapisano użycia wiedzy przez przebieg %s", run_id, exc_info=True)

    async def mark_restricted(self, run_id: str) -> None:
        """Przebieg zna treść o zawężonych odbiorcach (zapis w bazie, więc także po restarcie i na innym węźle)."""
        async with self.sessionmaker() as s:
            await s.merge(KnowledgeRestrictedRun(run_id=run_id))
            await s.commit()

    async def knows_restricted(self, run_id: str) -> bool:
        runs = await self.lineage(run_id) if self.lineage else [run_id]
        async with self.sessionmaker() as s:
            stmt = select(KnowledgeRestrictedRun.run_id).where(
                KnowledgeRestrictedRun.run_id.in_(runs)
            )
            return await s.scalar(stmt.limit(1)) is not None

    async def purge(self, s: AsyncSession, knowledge_id: str) -> None:
        """Usuwa indeks źródła (np. przed ponownym zbudowaniem)."""
        ids = list(
            await s.scalars(
                select(SourceDocument.id).where(SourceDocument.knowledge_id == knowledge_id)
            )
        )
        await index.delete_documents(s, ids)
        await s.execute(delete(SourceItem).where(SourceItem.knowledge_id == knowledge_id))


def location(d: SourceDocument) -> str:
    """Pełne położenie dokumentu: ścieżka pliku na serwerze, adres albo identyfikator u źródła."""
    if d.url.startswith("file:"):
        parsed = urlparse(d.url)
        return url2pathname(f"//{parsed.netloc}{parsed.path}" if parsed.netloc else parsed.path)
    if d.url:
        return d.url
    return "" if d.external_id == "text" else d.external_id


def document_out(d: SourceDocument) -> dict[str, Any]:
    return {
        "id": d.id,
        "item_id": d.item_id,
        "title": d.title,
        "url": d.url,
        "location": location(d),
        "version": d.version,
        "updated_at": d.remote_updated_at,
        "fetched_at": d.fetched_at.isoformat(),
        "attributes": d.attributes,
        "categories": classify.public(d.categories),
        "audience": d.audience,
    }

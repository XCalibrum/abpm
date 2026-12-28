# SPDX-License-Identifier: LicenseRef-ABPM
"""Powiązania wiedzy z tym, co z niej powstało (zgłoszenie, MR, skrypt, plik, odpowiedź).

Zasada dostępu jest jedna, w ``visible``: powiązanie nie może ujawnić wiedzy komuś, kto nie widzi źródła albo
dokumentu, do którego je przypięto. Każda droga do powiązań (API, narzędzia agenta, Budowniczy) przechodzi przez
``find`` albo ``get``.
"""

from __future__ import annotations

import re
from array import array
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Conflict, Forbidden, Issue, NotFound, ValidationFailed
from app.core.redaction import redact_text
from modules import agents, audit, identity
from modules.identity import Principal, access
from modules.sources import index
from modules.sources.models import KnowledgeRelation, KnowledgeUse, SourceDocument

KINDS = ("issue", "merge_request", "script", "file", "answer", "link", "other")
#: elementy XBPM: wartością jest identyfikator, a nazwę i dostęp sprawdza się przy każdym odczycie (``ELEMENTS``)
ELEMENT_KINDS = ("process_run", "conversation", "library_file", "record")
ALL_KINDS = (*KINDS, *ELEMENT_KINDS)
MAX_VALUE = 2000
MAX_TITLE = 300
MAX_NOTE = 8000
MAX_KEY = 300
#: ile najnowszych powiązań przegląda jedno wyszukiwanie
MAX_SCAN = 5000
#: ile wpisów podobnych znaczeniem dochodzi pod trafieniami po słowach i od jakiego podobieństwa
SIMILAR = 5
MIN_SIMILARITY = 0.2

#: identyfikatory (DEMO-101, plik.sql) zostają w całości, inaczej „demo” łapałoby wszystko
_WORD = re.compile(r"\w[\w\-.]*\w|\w{2,}", re.UNICODE)

#: dokumenty po (źródło, identyfikator u źródła)
Docs = dict[tuple[str, str], list[SourceDocument]]


@dataclass(frozen=True)
class Element:
    """Element XBPM, który pytający może otworzyć."""

    title: str
    url: str


#: elementy po (rodzaj, identyfikator), tylko dostępne dla pytającego
Elements = dict[tuple[str, str], Element]


class ElementPort(Protocol):
    """Przebiegi, rozmowy, pliki i rekordy innych modułów. Każdy z nich sam pilnuje swojego dostępu."""

    async def resolve(
        self, s: AsyncSession, user_id: str, wanted: dict[str, set[str]]
    ) -> Elements: ...

    async def page(
        self,
        s: AsyncSession,
        p: Principal,
        kind: str,
        q: str,
        object_id: str,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]: ...

    async def work_runs(self, s: AsyncSession, p: Principal, process_run_id: str) -> list[str]: ...


#: wpinane w ``app/wiring.py`` (``sources`` leży niżej niż moduły, z których pochodzą elementy)
ELEMENTS: list[ElementPort] = []


@dataclass(frozen=True)
class Found:
    row: KnowledgeRelation
    scope: index.Scope
    #: dokument, do którego przypięto powiązanie (``None`` = całe źródło albo dokument zniknął)
    document: SourceDocument | None
    score: float = 0.0
    #: czemu wpis pasuje: exact, text, similar (puste bez zapytania)
    match: str = ""
    #: cudzy wpis agenta w tle albo element XBPM bez dostępu: właściciel źródła wie, że jest, ale bez treści
    hidden: bool = False
    #: element XBPM, na który wskazuje powiązanie
    element: Element | None = None


def embedding_text(row: KnowledgeRelation) -> str:
    # identyfikator elementu XBPM nic nie znaczy, więc liczy się opis
    value = "" if row.kind in ELEMENT_KINDS and (row.title or row.note) else row.value
    return "\n".join(x for x in (row.title, value, row.note[:1500]) if x)


def value_key(value: str) -> str:
    key = " ".join(value.split()).casefold()
    if "://" in key:
        key = key.rstrip("/")
    return key[:MAX_KEY]


def scope_of(knowledge: agents.LibraryKnowledge) -> index.Scope:
    """Źródło z jego odbiorcami (do sprawdzania dostępu do powiązań)."""
    audience = dict((knowledge.config or {}).get("audience") or {})
    return index.Scope(knowledge.id, knowledge.title, knowledge.owner_id, audience)


def may_attach(scope: index.Scope, viewer: index.Viewer) -> bool:
    """Czy pytający należy do odbiorców całego źródła (wpis bez dokumentu)."""
    return index.allowed(scope.audience, viewer, scope.owner_id)


def private(row: KnowledgeRelation, viewer: index.Viewer) -> bool:
    """Wpis agenta w tle powstał z cudzej rozmowy albo przebiegu: treść jest tylko dla tamtej osoby."""
    return row.origin == "system" and bool(row.limited_to) and viewer.user_id != row.limited_to


def unseen(row: KnowledgeRelation, elements: Elements) -> bool:
    """Powiązanie z elementem XBPM, który zniknął albo którego pytający nie może otworzyć."""
    return row.kind in ELEMENT_KINDS and (row.kind, row.value) not in elements


async def _elements(
    s: AsyncSession, rows: list[KnowledgeRelation], viewer: index.Viewer
) -> Elements:
    wanted: dict[str, set[str]] = {}
    for row in rows:
        if row.kind in ELEMENT_KINDS:
            wanted.setdefault(row.kind, set()).add(row.value)
    if not wanted or not ELEMENTS or viewer.user_id is None:
        return {}
    return await ELEMENTS[0].resolve(s, viewer.user_id, wanted)


def visible(
    row: KnowledgeRelation,
    scope: index.Scope,
    docs: Docs,
    viewer: index.Viewer,
    elements: Elements,
    *,
    hidden: bool = False,
) -> bool:
    """Czy pytający może zobaczyć powiązanie (źródło już sprawdzone przez wołającego). ``hidden``: także cudze wpisy
    agenta w tle, które właściciel źródła może usunąć (wołający nie może pokazać ich treści, patrz ``to_dict``)."""
    if row.limited_to and viewer.user_id not in (row.limited_to, scope.owner_id):
        return False
    if private(row, viewer) and not hidden:
        return False
    if unseen(row, elements) and not (
        hidden and viewer.user_id in (scope.owner_id, row.created_by)
    ):
        return False
    if not row.document_ref:
        return index.allowed(scope.audience, viewer, scope.owner_id)
    found = docs.get((row.knowledge_id, row.document_ref))
    if not found:
        # dokument zniknął z indeksu: nie wiadomo, komu był dostępny, więc widzi go tylko właściciel źródła
        return viewer.user_id is not None and viewer.user_id == scope.owner_id
    return all(index.allowed(d.audience or scope.audience, viewer, scope.owner_id) for d in found)


def restricted(found: Found) -> bool:
    """Czy treść powiązania nie jest dla wszystkich (przebieg, który ją dostał, nie może jej rozgłaszać)."""
    audience = (found.document.audience if found.document else None) or found.scope.audience
    # nazwę elementu XBPM zna tylko ten, kto ma do niego dostęp
    return bool(found.row.limited_to) or bool(found.element) or index.restricted(audience)


async def _documents(s: AsyncSession, rows: list[KnowledgeRelation]) -> Docs:
    refs = {r.document_ref for r in rows if r.document_ref}
    ids = {r.knowledge_id for r in rows if r.document_ref}
    if not refs:
        return {}
    out: Docs = {}
    ordered = sorted(refs)
    for start in range(0, len(ordered), 500):
        for d in await s.scalars(
            select(SourceDocument).where(
                SourceDocument.knowledge_id.in_(ids),
                SourceDocument.external_id.in_(ordered[start : start + 500]),
            )
        ):
            out.setdefault((d.knowledge_id, d.external_id), []).append(d)
    return out


def _score(row: KnowledgeRelation, key: str, words: list[str], name: str = "") -> float:
    """Dokładna wartość wygrywa, potem fragment wartości, potem słowa w tytule, wartości i notatce."""
    if row.value_key == key:
        return 3.0
    if key and key in row.value_key:
        return 2.0
    if not words:
        return 0.0
    hay = f"{name}\n{row.title}\n{row.value}\n{row.note}".casefold()
    hits = sum(1 for w in words if w in hay)
    return hits / len(words) if hits * 2 >= len(words) else 0.0


async def find(
    s: AsyncSession,
    scopes: list[index.Scope],
    viewer: index.Viewer,
    *,
    query: str = "",
    kind: str = "",
    document_ref: str | None = None,
    vector: bytes | None = None,
    model: str = "",
    limit: int = 25,
    offset: int = 0,
    hidden: bool = False,
    where: ColumnElement[bool] | None = None,
) -> tuple[list[Found], int]:
    """Powiązania widoczne dla pytającego. Bez ``query`` od najnowszych, z nim od najtrafniejszych."""
    by_id = {x.id: x for x in scopes}
    if not by_id:
        return [], 0
    stmt = select(KnowledgeRelation).where(KnowledgeRelation.knowledge_id.in_(list(by_id)))
    if kind:
        stmt = stmt.where(KnowledgeRelation.kind == kind)
    if document_ref is not None:
        stmt = stmt.where(KnowledgeRelation.document_ref == document_ref)
    if where is not None:
        stmt = stmt.where(where)
    rows = list(
        await s.scalars(
            stmt.order_by(KnowledgeRelation.created_at.desc(), KnowledgeRelation.id.desc()).limit(
                MAX_SCAN
            )
        )
    )
    docs = await _documents(s, rows)
    elements = await _elements(s, rows, viewer)
    key = value_key(query)
    words = [w.casefold() for w in _WORD.findall(query)][:12]
    wanted = array("f")
    if vector:
        wanted.frombytes(vector)
    out: list[Found] = []
    similar: list[Found] = []
    for row in rows:
        scope = by_id[row.knowledge_id]
        # zapytaniem nie da się sondować treści cudzego wpisu
        if not visible(row, scope, docs, viewer, elements, hidden=hidden and not key):
            continue
        element = elements.get((row.kind, row.value))
        attached = docs.get((row.knowledge_id, row.document_ref)) if row.document_ref else None
        document = attached[0] if attached else None
        if not key:
            blank = private(row, viewer) or unseen(row, elements)
            out.append(Found(row, scope, document, hidden=blank, element=element))
            continue
        score = _score(row, key, words, element.title if element else "")
        if score > 0:
            match = "exact" if score == 3.0 else "text"
            out.append(Found(row, scope, document, score, match, element=element))
        elif vector and row.vector is not None and row.model == model:
            near = index.dot(wanted, row.vector)
            if near >= MIN_SIMILARITY:
                similar.append(Found(row, scope, document, near * 0.4, "similar", element=element))
    if key:
        # stabilne sortowanie: przy równej trafności najnowsze zostają wyżej
        out.sort(key=lambda f: -f.score)
        out += sorted(similar, key=lambda f: -f.score)[:SIMILAR]
    return out[offset : offset + limit], len(out)


async def get(
    s: AsyncSession,
    scope: index.Scope,
    viewer: index.Viewer,
    relation_id: str,
    *,
    hidden: bool = False,
) -> Found:
    """Jedno powiązanie. Brak i brak dostępu wyglądają tak samo."""
    row = await s.get(KnowledgeRelation, relation_id)
    if row is None or row.knowledge_id != scope.id:
        raise NotFound("powiązanie", relation_id)
    docs = await _documents(s, [row])
    elements = await _elements(s, [row], viewer)
    if not visible(row, scope, docs, viewer, elements, hidden=hidden):
        raise NotFound("powiązanie", relation_id)
    attached = docs.get((row.knowledge_id, row.document_ref)) if row.document_ref else None
    return Found(
        row,
        scope,
        attached[0] if attached else None,
        hidden=private(row, viewer) or unseen(row, elements),
        element=elements.get((row.kind, row.value)),
    )


def clean(kind: str, value: str, title: str, note: str) -> tuple[str, str, str, str]:
    """Sprawdzone i pozbawione sekretów pola powiązania."""
    value, title, note = value.strip(), title.strip(), note.strip()
    issues = []
    if kind not in ALL_KINDS:
        names = ", ".join(ALL_KINDS)
        issues.append(Issue("sources.relation_kind", f"Wybierz rodzaj z listy: {names}.", "kind"))
    if not value:
        issues.append(
            Issue(
                "sources.relation_value", "Podaj, z czym powiązać (numer, adres, nazwa).", "value"
            )
        )
    for name, text, limit in (
        ("value", value, MAX_VALUE),
        ("title", title, MAX_TITLE),
        ("note", note, MAX_NOTE),
    ):
        if len(text) > limit:
            issues.append(
                Issue("sources.relation_long", f"Skróć do {limit} znaków.", name, {"limit": limit})
            )
    if issues:
        raise ValidationFailed("Popraw zaznaczone pola.", issues)
    if kind not in ELEMENT_KINDS:
        value = redact_text(value)
    return kind, value, redact_text(title), redact_text(note)


async def _check_element(s: AsyncSession, viewer: index.Viewer, kind: str, value: str) -> None:
    """Wskazać wolno tylko element, który się widzi. Brak i brak dostępu wyglądają tak samo."""
    if kind not in ELEMENT_KINDS:
        return
    found: Elements = {}
    if ELEMENTS and viewer.user_id is not None:
        found = await ELEMENTS[0].resolve(s, viewer.user_id, {kind: {value}})
    if (kind, value) not in found:
        message = "Ten element nie istnieje albo nie masz do niego dostępu. Wybierz inny."
        raise ValidationFailed(message, [Issue("sources.relation_element", message, "value")])


async def _duplicate(
    s: AsyncSession,
    scope: index.Scope,
    viewer: index.Viewer,
    document_ref: str,
    kind: str,
    key: str,
) -> KnowledgeRelation | None:
    """To samo powiązanie, które pytający już widzi. Cudzego ukrytego nie zdradza."""
    rows = list(
        await s.scalars(
            select(KnowledgeRelation).where(
                KnowledgeRelation.knowledge_id == scope.id,
                KnowledgeRelation.document_ref == document_ref,
                KnowledgeRelation.kind == kind,
                KnowledgeRelation.value_key == key,
            )
        )
    )
    docs = await _documents(s, rows)
    elements = await _elements(s, rows, viewer)
    return next((r for r in rows if visible(r, scope, docs, viewer, elements)), None)


async def add(
    s: AsyncSession,
    scope: index.Scope,
    viewer: index.Viewer,
    *,
    document_ref: str,
    kind: str,
    value: str,
    title: str = "",
    note: str = "",
    origin: str = "human",
    agent_id: str | None = None,
    run_id: str | None = None,
    limited_to: str | None = None,
) -> tuple[KnowledgeRelation, bool]:
    """Dodaje powiązanie. Istniejące identyczne zwraca z ``False`` (bez zmian)."""
    kind, value, title, note = clean(kind, value, title, note)
    await _check_element(s, viewer, kind, value)
    key = value_key(value)
    if existing := await _duplicate(s, scope, viewer, document_ref, kind, key):
        return existing, False
    row = KnowledgeRelation(
        knowledge_id=scope.id,
        document_ref=document_ref,
        kind=kind,
        value=value,
        value_key=key,
        title=title,
        note=note,
        origin=origin,
        created_by=viewer.user_id or "",
        agent_id=agent_id,
        run_id=run_id,
        limited_to=limited_to,
    )
    s.add(row)
    await s.flush()
    audit.record(
        s,
        action="knowledge.relation_add",
        actor_type=audit.ActorType.USER if origin == "human" else audit.ActorType.AGENT,
        actor_id=viewer.user_id if origin == "human" else agent_id,
        target_type="knowledge",
        target_id=scope.id,
        run_id=run_id,
        data={"relation_id": row.id, "kind": kind},
    )
    return row, True


def can_change(actor: Principal, found: Found) -> bool:
    """Autor albo osoba, która może edytować źródło."""
    return found.row.created_by == actor.user_id or access.can_edit(actor, found.scope.owner_id)


def can_release(actor: Principal, found: Found) -> bool:
    """Kto może udostępnić ograniczony wpis: edytujący źródło, a wpis agenta w tle także osoba, z której pracy
    powstał."""
    row = found.row
    if not row.limited_to or found.hidden:
        return False
    author = row.origin == "system" and row.limited_to == actor.user_id
    return author or access.can_edit(actor, found.scope.owner_id)


async def update(
    s: AsyncSession,
    actor: Principal,
    viewer: index.Viewer,
    found: Found,
    *,
    document_ref: str,
    kind: str,
    value: str,
    title: str,
    note: str,
    release: bool = False,
) -> KnowledgeRelation:
    if not can_change(actor, found):
        raise Forbidden()
    row = found.row
    kind, value, title, note = clean(kind, value, title, note)
    await _check_element(s, viewer, kind, value)
    key = value_key(value)
    twin = await _duplicate(s, found.scope, viewer, document_ref, kind, key)
    if twin is not None and twin.id != row.id:
        raise Conflict("sources.relation_exists", "Takie powiązanie już jest na liście.")
    if release:
        if not can_release(actor, found):
            raise Forbidden(
                "Udostępnić może autor wpisu z tła albo osoba, która może edytować źródło."
            )
        row.limited_to = None
    before = embedding_text(row)
    row.document_ref, row.kind, row.value, row.value_key = document_ref, kind, value, key
    row.title, row.note = title, note
    if embedding_text(row) != before:
        row.vector, row.model = None, ""  # nowa treść: wektor do policzenia
    audit.record(
        s,
        action="knowledge.relation_update",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="knowledge",
        target_id=found.scope.id,
        data={"relation_id": row.id, "released": release},
    )
    await s.flush()
    return row


async def remove(s: AsyncSession, actor: Principal, found: Found) -> None:
    if not can_change(actor, found):
        raise Forbidden()
    audit.record(
        s,
        action="knowledge.relation_delete",
        actor_type=audit.ActorType.USER,
        actor_id=actor.user_id,
        target_type="knowledge",
        target_id=found.scope.id,
        data={"relation_id": found.row.id, "kind": found.row.kind},
    )
    await s.delete(found.row)


#: ile dokumentów i powiązań pokazuje jeden wynik
MAX_WORK = 50


async def visible_sources(s: AsyncSession, p: Principal) -> list[index.Scope]:
    """Wszystkie źródła, które pytający widzi."""
    stmt = select(agents.LibraryKnowledge)
    if (clause := access.visible_clause(agents.LibraryKnowledge, p)) is not None:
        stmt = stmt.where(clause)
    return [scope_of(k) for k in await s.scalars(stmt)]


async def of_work(
    s: AsyncSession, p: Principal, viewer: index.Viewer, run_id: str
) -> tuple[list[dict[str, Any]], list[Found]]:
    """Z jaką wiedzą powstał wynik przebiegu procesu i z czym go powiązano. Tylko to, co pytający i tak widzi."""
    if not ELEMENTS:
        return [], []
    runs = await ELEMENTS[0].work_runs(s, p, run_id)
    scopes = await visible_sources(s, p)
    by_id = {x.id: x for x in scopes}
    documents: dict[str, dict[str, Any]] = {}
    for start in range(0, len(runs), 500):
        used = await s.scalars(
            select(SourceDocument)
            .join(
                KnowledgeUse,
                and_(
                    KnowledgeUse.knowledge_id == SourceDocument.knowledge_id,
                    KnowledgeUse.document_ref == SourceDocument.external_id,
                ),
            )
            .where(KnowledgeUse.run_id.in_(runs[start : start + 500]), KnowledgeUse.read.is_(True))
            .order_by(KnowledgeUse.created_at)
        )
        for doc in used:
            scope = by_id.get(doc.knowledge_id)
            if scope and index.allowed(doc.audience or scope.audience, viewer, scope.owner_id):
                documents[doc.id] = {
                    "id": doc.id,
                    "title": doc.title,
                    "knowledge_id": scope.id,
                    "knowledge_title": scope.title,
                }
    itself = and_(KnowledgeRelation.kind == "process_run", KnowledgeRelation.value == run_id)
    found, _ = await find(
        s,
        scopes,
        viewer,
        where=or_(KnowledgeRelation.run_id.in_([run_id, *runs[:5000]]), itself),
        limit=MAX_WORK,
    )
    return list(documents.values())[:MAX_WORK], found


async def names(s: AsyncSession, found: list[Found]) -> dict[str, str]:
    """Nazwy autorów powiązań (użytkownicy i agenci)."""
    users = {f.row.created_by for f in found if f.row.created_by}
    users |= {f.row.limited_to for f in found if f.row.limited_to}
    agent_ids = {f.row.agent_id for f in found if f.row.agent_id}
    out: dict[str, str] = {}
    if users:
        for u in await s.scalars(select(identity.User).where(identity.User.id.in_(users))):
            out[u.id] = u.display_name or u.username
    for agent_id in agent_ids:
        if agent := await s.get(agents.Agent, agent_id):
            out[agent_id] = agent.name
    return out


def to_dict(f: Found, people: dict[str, str]) -> dict[str, Any]:
    row = f.row
    out = {
        "id": row.id,
        "knowledge_id": row.knowledge_id,
        "knowledge_title": f.scope.title,
        "document_id": f.document.id if f.document else None,
        "document_title": f.document.title if f.document else None,
        "document_missing": bool(row.document_ref) and f.document is None,
        "kind": row.kind,
        "value": row.value,
        "title": row.title,
        "note": row.note,
        "origin": row.origin,
        "match": f.match,
        "author": people.get(row.created_by, ""),
        "agent": people.get(row.agent_id or ""),
        "limited_to": people.get(row.limited_to or "", "") if row.limited_to else None,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
        "hidden": f.hidden,
        "element": {"title": f.element.title, "url": f.element.url} if f.element else None,
    }
    if f.hidden:
        out.update(value="", title="", note="", author="", document_id=None, document_title=None)
    return out

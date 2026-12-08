# SPDX-License-Identifier: LicenseRef-ABPM
"""„Dane z XBPM” (etap 12, D5): indeks wektorowy rekordów obiektów do wyszukiwania przez agentów.

Tekst rekordu powstaje z etykiet pól i wartości (bez pól poufnych i ukrytych). Osadzenia liczy serwer API zgodnego
z OpenAI (``/embeddings``, model z Ustawień) przez wstrzykiwany port ``Embedder``. Zadanie w tle porównuje czas zmiany
rekordu i podpis pól definicji, więc obejmuje nowe zapisy, istniejące rekordy i zmiany definicji. Wektory w SQLite
(JSON), kosinus w Pythonie. Bez modelu osadzeń wyszukiwanie spada do dopasowania słów w tekście rekordu.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import utcnow
from modules.objects import records
from modules.objects.models import ObjectDef, ObjectRecord, ObjectRecordVector
from modules.objects.service import upgrade_fields

log = logging.getLogger("abpm.objects.vectors")

#: teksty → wektory albo ``None`` (brak modelu osadzeń albo serwer nie odpowiada); drugi element: nazwa modelu
Embedder = Callable[[list[str]], Awaitable[tuple[list[list[float]] | None, str]]]
#: nazwa modelu osadzeń z Ustawień (pusta = brak), bez liczenia wektorów
ModelName = Callable[[], Awaitable[str]]

BATCH = 32
TICK_SECONDS = 10
MAX_TEXT = 4000


def _published(obj: ObjectDef) -> list[dict[str, Any]]:
    # stary zapis opcji (napisy) jako {key, label}, inaczej _value pada na o["key"]
    return upgrade_fields([f for f in (obj.published_fields or []) if not f.get("hidden")])


def fields_sig(obj: ObjectDef) -> str:
    """Podpis pól wpływających na tekst rekordu (zmiana etykiet, opcji, poufności = przeliczenie)."""
    raw = json.dumps(
        [
            [f["key"], f["label"], f.get("confidential", False), f.get("options", [])]
            for f in _published(obj)
        ],
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _value(field: dict[str, Any], value: Any) -> str:
    labels: dict[str, str] = {
        str(o.get("key")): str(o.get("label"))
        for o in field.get("options") or []
        if isinstance(o, dict)
    }
    if isinstance(value, list):
        return ", ".join(labels.get(str(v), str(v)) for v in value)
    if isinstance(value, dict):
        return str(value.get("name") or "")  # plik: nazwa
    if isinstance(value, bool):
        return "tak" if value else "nie"
    return str(labels.get(str(value), str(value)))


def record_text(obj: ObjectDef, data: dict[str, Any]) -> str:
    """„Etykieta: wartość” w kolejnych liniach, bez pól poufnych i ukrytych."""
    lines = [obj.name]
    for f in _published(obj):
        if f.get("confidential"):
            continue
        v = data.get(f["key"])
        if v in (None, "", [], {}):
            continue
        lines.append(f"{f['label']}: {_value(f, v)}")
    return "\n".join(lines)[:MAX_TEXT]


def public_data(obj: ObjectDef, data: dict[str, Any]) -> dict[str, Any]:
    """Dane rekordu dla agenta: etykiety pól, bez pól ukrytych, poufne jako ``[POUFNE]``."""
    out: dict[str, Any] = {}
    for f in _published(obj):
        v = data.get(f["key"])
        if v in (None, "", [], {}):
            continue
        out[f["label"]] = records.CONFIDENTIAL_MASK if f.get("confidential") else _value(f, v)
    return out


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


_WORD = re.compile(r"\w{2,}", re.UNICODE)


def word_score(query: str, text: str) -> float:
    words = {w.lower() for w in _WORD.findall(query)}
    if not words:
        return 0.0
    hay = text.lower()
    return sum(1 for w in words if w in hay) / len(words)


class VectorIndex:
    """Indeks rekordów: odświeżanie w tle (tylko węzeł prowadzący pracę w tle) i wyszukiwanie."""

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        embed: Embedder | None = None,
        model_name: ModelName | None = None,
    ) -> None:
        self.sessionmaker = sessionmaker
        self.embed = embed
        self.model_name = model_name
        self.last_refresh: datetime | None = None
        self.last_error: str | None = None

    async def refresh(self, limit: int = 500) -> int:
        """Przelicza nieaktualne wpisy (nowe i zmienione rekordy, zmienione definicje, wektory z innego modelu
        niż bieżący), usuwa wpisy usuniętych. Po zmianie modelu stare wektory przechodzą partiami, bez kasowania."""
        done = 0
        current = ""
        if self.embed is not None and self.model_name is not None:
            try:
                current = (await self.model_name()).strip()
            except Exception as exc:
                self.last_error = str(exc)[:300] or exc.__class__.__name__
        async with self.sessionmaker() as s:
            await s.execute(
                delete(ObjectRecordVector).where(
                    ObjectRecordVector.record_id.in_(
                        select(ObjectRecord.id).where(ObjectRecord.deleted_at.is_not(None))
                    )
                )
            )
            objs = {
                o.id: o
                for o in await s.scalars(
                    select(ObjectDef).where(ObjectDef.published_fields.is_not(None))
                )
            }
            sigs = {oid: fields_sig(o) for oid, o in objs.items()}
            known = {v.record_id: v for v in await s.scalars(select(ObjectRecordVector))}
            stale: list[tuple[ObjectRecord, ObjectRecordVector | None]] = []
            for rec in await s.scalars(
                select(ObjectRecord).where(
                    ObjectRecord.deleted_at.is_(None), ObjectRecord.object_id.in_(list(objs))
                )
            ):
                row = known.get(rec.id)
                if (
                    row is None
                    or row.record_updated_at != rec.updated_at
                    or row.fields_sig != sigs[rec.object_id]
                    or (row.vector is None and self.embed is not None)
                    or (current and row.vector is not None and row.model != current)
                ):
                    stale.append((rec, row))
                if len(stale) >= limit:
                    break
            for start in range(0, len(stale), BATCH):
                chunk = stale[start : start + BATCH]
                texts = [record_text(objs[r.object_id], r.data) for r, _ in chunk]
                vectors, model = (None, "")
                if self.embed is not None:
                    try:
                        vectors, model = await self.embed(texts)
                        self.last_error = None
                    except (
                        Exception
                    ) as exc:  # serwer osadzeń nie odpowiada: tekst zostaje, wektor później
                        self.last_error = str(exc)[:300] or exc.__class__.__name__
                for i, (rec, row) in enumerate(chunk):
                    vec = vectors[i] if vectors and i < len(vectors) else None
                    if row is None:
                        row = ObjectRecordVector(record_id=rec.id, object_id=rec.object_id)
                        s.add(row)
                    row.text = texts[i]
                    row.vector = vec
                    row.model = model if vec is not None else ""
                    row.record_updated_at = rec.updated_at
                    row.fields_sig = sigs[rec.object_id]
                    row.updated_at = utcnow()
                    done += 1
            await s.commit()
        self.last_refresh = utcnow()
        return done

    async def rebuild(self) -> int:
        """Przebudowa: wszystkie wpisy od nowa (np. po zmianie modelu osadzeń)."""
        async with self.sessionmaker() as s:
            await s.execute(delete(ObjectRecordVector))
            await s.commit()
        total = 0
        while (n := await self.refresh()) > 0:
            total += n
        return total

    async def status(self, s: AsyncSession) -> dict[str, Any]:
        records_total = await s.scalar(
            select(func.count()).select_from(ObjectRecord).where(ObjectRecord.deleted_at.is_(None))
        )
        indexed = await s.scalar(select(func.count()).select_from(ObjectRecordVector))
        with_vector = await s.scalar(
            select(func.count())
            .select_from(ObjectRecordVector)
            .where(ObjectRecordVector.model != "")
        )
        last = await s.scalar(select(func.max(ObjectRecordVector.updated_at)))
        return {
            "records": int(records_total or 0),
            "indexed": int(indexed or 0),
            "with_vectors": int(with_vector or 0),
            "updated_at": last.isoformat() if last else None,
            "error": self.last_error,
        }

    async def search(
        self, s: AsyncSession, query: str, object_ids: list[str] | None, limit: int = 5
    ) -> list[dict[str, Any]]:
        """Najbliższe rekordy: kosinus, gdy jest model osadzeń, inaczej dopasowanie słów."""
        stmt = (
            select(ObjectRecordVector, ObjectRecord, ObjectDef)
            .join(ObjectRecord, ObjectRecord.id == ObjectRecordVector.record_id)
            .join(ObjectDef, ObjectDef.id == ObjectRecord.object_id)
            .where(ObjectRecord.deleted_at.is_(None))
        )
        if object_ids:
            stmt = stmt.where(ObjectRecord.object_id.in_(object_ids))
        rows = list((await s.execute(stmt)).all())
        query_vec: list[float] | None = None
        model = ""
        if self.embed is not None and any(v.model for v, _r, _o in rows):
            try:
                got, model = await self.embed([query])
                query_vec = got[0] if got else None
            except Exception as exc:
                self.last_error = str(exc)[:300] or exc.__class__.__name__
        scored: list[tuple[float, Any, Any, Any]] = []
        for vec, rec, obj in rows:
            if query_vec is not None and vec.vector and vec.model == model:
                score = cosine(query_vec, vec.vector)
            else:
                score = word_score(query, vec.text) * (0.5 if query_vec is not None else 1.0)
            if score > 0:
                scored.append((score, vec, rec, obj))
        scored.sort(key=lambda x: -x[0])
        return [
            {
                "object": obj.name,
                "object_id": obj.id,
                "record_id": rec.id,
                "score": round(score, 3),
                "data": public_data(obj, rec.data),
            }
            for score, _vec, rec, obj in scored[: max(1, min(limit, 20))]
        ]

    async def loop(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("Odświeżanie indeksu wektorowego obiektów zawiodło")
            await asyncio.sleep(TICK_SECONDS)

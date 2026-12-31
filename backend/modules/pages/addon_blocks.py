# SPDX-License-Identifier: LicenseRef-ABPM
"""Komponent „addon”: klocek strony dostarczany przez dodatek (np. „Rozmowa z agentem” z Talkera).

Moduł stron nie zna dodatków. Pyta dostawcę (A42 ustawia ``BLOCKS``), jakie są klocki, co można w nich wskazać i jak
otworzyć wskazany element. Otwarcie daje token publicznej strony dodatku, której ``web/public.js`` rysuje klocek.
Dostęp do strony XBPM sprawdza wywołujący, a kto może skorzystać z samego elementu, rozstrzyga dodatek.
"""

from __future__ import annotations

from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError, NotFound
from modules.identity import Principal
from modules.pages.models import Page
from modules.pages.spec import Component, PageSpec


class BlockProvider(Protocol):
    def page_blocks(self) -> list[dict[str, Any]]:
        """``{addon_id, block, label: {pl, en}, hint: {pl, en}}`` włączonych dodatków."""

    async def page_block_choices(
        self,
        s: AsyncSession,
        actor: Principal,
        addon_id: str,
        block: str,
        *,
        q: str,
        ids: list[str],
        limit: int,
        offset: int,
    ) -> dict[str, Any]: ...

    async def page_block_allowed(
        self, s: AsyncSession, actor: Principal, addon_id: str, block: str, item_id: str
    ) -> bool:
        """Czy ta osoba może pokazać element oglądającym stronę."""

    async def page_block_open(
        self, s: AsyncSession, addon_id: str, block: str, item_id: str
    ) -> str | None:
        """Token publicznej strony dodatku albo ``None``, gdy elementu już nie ma."""


#: ustawia je moduł dodatków przy starcie
BLOCKS: list[BlockProvider] = []

Ref = tuple[str, str, str]


def ref(c: Component) -> Ref:
    return c.addon_id, c.block, c.item_id


def provider() -> BlockProvider:
    if not BLOCKS:
        raise NotFound("klocek dodatku", "")
    return BLOCKS[0]


def available() -> list[dict[str, Any]]:
    return BLOCKS[0].page_blocks() if BLOCKS else []


async def problem(s: AsyncSession, actor: Principal, c: Component, kept: set[Ref]) -> str:
    """Nowo wskazany element musi móc pokazać zapisujący. Wskazany wcześniej zostaje, także gdy stronę zmienia
    ktoś bez prawa do elementu albo dodatek jest wyłączony."""
    if not c.item_id or ref(c) in kept:
        return ""
    try:
        if await provider().page_block_allowed(s, actor, *ref(c)):
            return ""
    except DomainError:
        pass
    return "Element dodatku nie istnieje albo nie możesz go pokazać na stronie."


async def opened(s: AsyncSession, spec: PageSpec, component_id: str) -> dict[str, str]:
    c = next((x for x in spec.components if x.id == component_id and x.type == "addon"), None)
    if c is None:
        raise NotFound("komponent", component_id)
    token = await provider().page_block_open(s, *ref(c)) if c.item_id else None
    if not token:
        raise DomainError(
            "pages.addon_missing", "Ten element jest teraz niedostępny.", status_code=404
        )
    return {"addon_id": c.addon_id, "token": token}


async def pages_with(s: AsyncSession, addon_id: str, block: str, item_id: str) -> list[Page]:
    """Strony (szkic albo wersja opublikowana), na których stoi ten element dodatku."""

    def uses(page: Page) -> bool:
        used = [*(page.components or []), *(page.published_components or [])]
        return any(
            c.get("type") == "addon"
            and (c.get("addon_id"), c.get("block"), c.get("item_id")) == (addon_id, block, item_id)
            for c in used
        )

    return [p for p in await s.scalars(select(Page).order_by(Page.name)) if uses(p)]

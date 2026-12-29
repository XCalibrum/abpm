# SPDX-License-Identifier: LicenseRef-ABPM
"""Składa wiadomość z tego, czego moduł ``mail`` nie widzi: języków, tłumaczeń, logo i biblioteki zdjęć."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFound
from modules import files, mail, settings, translations

#: odnośniki pól w tłumaczeniach: ``mail:<wiadomość>:subject|body`` i ``mail:footer``
PREFIX = "mail:"


class MailContent:
    def __init__(self, timezone: str) -> None:
        self.timezone = timezone

    async def main_language(self, s: AsyncSession) -> str:
        languages = (await translations.snapshot(s))["languages"]
        return next((str(x["code"]) for x in languages if x["slot"] == 1), "pl")

    def when(self, moment: datetime, locale: str) -> str:
        """Termin w strefie firmy, z przesunięciem, bo odbiorca może być gdzie indziej."""
        local = moment.astimezone(ZoneInfo(self.timezone))
        offset = local.strftime("%z")
        zone = f"UTC{offset[:3]}:{offset[3:]}"
        pattern = "%d.%m.%Y, %H:%M" if locale == "pl" else "%d %b %Y, %H:%M"
        return f"{local.strftime(pattern)} ({zone})"

    async def picture(self, s: AsyncSession, image_id: str) -> mail.Picture | None:
        """Zdjęcie z biblioteki; usunięte albo nieczytelne w poczcie po prostu znika z wiadomości."""
        if not image_id:
            return None
        try:
            row = await files.images.get(s, image_id)
        except NotFound:
            return None
        await s.refresh(row, ["data"])
        data = files.images.describe(row)
        picture = mail.Picture(row.data, row.content_type, data["width"], data["height"])
        return picture if picture.usable else None

    async def company_logo(self, s: AsyncSession) -> str:
        return str(await settings.get_value(s, settings.LOGO) or "")

    async def pictures(
        self, s: AsyncSession, design: mail.Design
    ) -> tuple[mail.Picture | None, mail.Picture | None]:
        logo = design.logo_id or await self.company_logo(s)
        return await self.picture(s, logo), await self.picture(s, design.header_id)

    async def _translations(self, s: AsyncSession, key: str) -> dict[str, dict[str, str]]:
        out: dict[str, dict[str, str]] = {}
        refs = [("subject", f"{PREFIX}{key}:subject"), ("body", f"{PREFIX}{key}:body")]
        for name, ref in [*refs, ("footer", f"{PREFIX}footer")]:
            for locale, value in (await translations.field_values(s, ref)).items():
                out.setdefault(locale, {})[name] = value
        return out

    async def compose(
        self,
        s: AsyncSession,
        key: str,
        values: dict[str, str],
        locales: list[str],
        *,
        design: mail.Design | None = None,
        theme: str = "",
    ) -> mail.Composed:
        """``locales`` od najważniejszego (odbiorca, usługa); język główny dochodzi sam."""
        design = design or await mail.load_design(s)
        logo, header = await self.pictures(s, design)
        return mail.compose(
            key,
            design,
            values,
            locales,
            await self.main_language(s),
            await self._translations(s, key),
            logo=logo,
            header=header,
            theme=theme,
        )

    async def framed(
        self, s: AsyncSession, body: str, *, is_html: bool
    ) -> tuple[str, mail.Rich] | None:
        """Wiadomość agenta w ramce ze stopką. ``None``, gdy administrator tego nie włączył."""
        design = await mail.load_design(s)
        if not design.agent_frame:
            return None
        logo, header = await self.pictures(s, design)
        return mail.wrap(
            body,
            design,
            await self.main_language(s),
            is_html=is_html,
            logo=logo,
            header=header,
        )

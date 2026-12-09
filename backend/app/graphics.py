# SPDX-License-Identifier: LicenseRef-ABPM
"""Rysowanie obrazków i wykresów przez agenta: grupa narzędzi ``graphics`` i wspólny styl z ustawień systemu.

Agent zapisuje plik SVG w katalogu roboczym, a rozmowa pokazuje go pod odpowiedzią (jako obraz, nigdy jako strona).
Opis stylu (paleta, czcionka, układ) ustawia administrator w Ustawieniach, więc wszystkie grafiki wyglądają tak samo.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules import agents, settings

GROUP = "graphics"


async def prompt_for(s: AsyncSession, spec: agents.ResolvedAgentSpec, _run_id: str) -> str:
    if GROUP not in spec.builtin_tools:
        return ""
    style = str(await settings.get_value(s, settings.GRAPHICS_STYLE)).strip()
    return (
        "\n\n# Obrazki i wykresy\n"
        "Gdy ktoś prosi o wykres, schemat albo obrazek, narysuj go jako samodzielny plik SVG (bez skryptów i bez "
        "zewnętrznych zasobów, z atrybutami width, height i viewBox) i zapisz go narzędziem Write w bieżącym katalogu "
        "roboczym pod opisową nazwą z rozszerzeniem .svg. Dane do wykresu bierz z rozmowy, z narzędzi XBPM albo z wiedzy, "
        "nie wymyślaj liczb. W odpowiedzi opisz krótko, co przedstawia grafika. Plik pojawi się pod odpowiedzią.\n"
        f"Styl wszystkich grafik w firmie: {style}\n"
        if style
        else "\n\n# Obrazki i wykresy\nRysuj jako samodzielne pliki SVG zapisane narzędziem Write w bieżącym katalogu roboczym.\n"
    )

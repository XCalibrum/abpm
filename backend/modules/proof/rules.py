# SPDX-License-Identifier: LicenseRef-ABPM
"""Teksty dla agenta: zasada zgłaszania wartości policzonych i polecenie jednej poprawki.

Same te teksty nigdy nie są źródłem. Zasada wypada z polecenia przed sprawdzeniem, a polecenie poprawki wymienia
wartości bez pokrycia, więc jako źródło potwierdzałoby każdy błąd.
"""

from __future__ import annotations

from collections.abc import Sequence

RULE = """\
Wynik zostanie sprawdzony ze źródłami. Liczby, daty i numery przepisuj dokładnie z wyników narzędzi i danych wejściowych. \
Wartości, których tam nie ma wprost (suma, różnica, procent, liczba pozycji, termin), zgłoś na końcu odpowiedzi:
```abpm-proof
{"claims": [{"id": "c1", "kind": "calc", "from": ["t1:items[*].total"], "expr": "sum(s1)", "value": "<tak jak w tekście>"}]}
```
`from`: numer z początku wyniku narzędzia i ścieżka pola (`[*]` to wszystkie pozycje listy), nazwa narzędzia bez numeru \
albo `input`. `expr`: `s1`, `s2` to kolejne źródła z `from`, możesz też użyć id innego twierdzenia i liczb ze źródła (daty w cudzysłowie). \
Działania: + - * / round sum avg count min max abs, data plus liczba dni. Wartość z własnej wiedzy zgłoś jako \
{"id", "kind": "opinion", "value"}. Gdy takich wartości nie ma, pomiń blok."""

#: początek polecenia poprawki, po nim sprawdzacz poznaje, że to nie są dane wejściowe
FIX_PREFIX = "[XBPM: sprawdzenie wyniku ze źródłami]"
MAX_FIX_ITEMS = 20
_REASONS = {
    "not_in_sources": "nie ma jej w wynikach narzędzi ani w danych wejściowych",
    "claim_refuted": "wskazane źródło albo działanie daje inną wartość",
    "claim_unknown": "działania nie da się potwierdzić podanymi źródłami",
}


def fix_prompt(items: Sequence[tuple[str, str]]) -> str:
    """Polecenie poprawki: ``items`` to pary (fragment wyniku agenta, powód)."""
    lines = "\n".join(
        f"- {text}: {_REASONS.get(why, _REASONS['not_in_sources'])}" for text, why in items
    )
    return (
        f"{FIX_PREFIX}\nTych wartości z Twojego wyniku nie potwierdzają źródła:\n{lines}\n\n"
        "Popraw błędne wartości, a do policzonych dodaj twierdzenie `calc` w bloku `abpm-proof`. Czego nie da się "
        "potwierdzić, usuń albo zgłoś jako `opinion`. Nie powtarzaj działań, które coś zapisują. Zwróć cały wynik "
        "jeszcze raz, w tej samej postaci, z wszystkimi blokami i końcowymi liniami, bez komentarza o poprawkach."
    )


def own_prompt(prompt: str) -> str:
    """Polecenie bez tekstów dodanych przez sprawdzacz: tylko to, co naprawdę jest daną wejściową."""
    if FIX_PREFIX in prompt:
        prompt = prompt[: prompt.index(FIX_PREFIX)]
    return prompt.replace(RULE, "").strip()


__all__ = ["FIX_PREFIX", "MAX_FIX_ITEMS", "RULE", "fix_prompt", "own_prompt"]

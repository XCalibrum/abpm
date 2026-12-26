# CHANGELOG: proof

## 0.2.0 (2026-12-26)
- `calc` podaje źródła w `from` (numer wyniku i ścieżka, także `[*]`) i działanie na `s1`, `s2`. Doszły `count`, `avg`, daty i limity działania.
- Zasada dla agenta (`RULE`), polecenie poprawki (`fix_prompt`), wyrok kroku (`gate.py`) i `check_run` dla silnika.
- Teksty sprawdzacza i odpowiedzi innych agentów nie są źródłem. Pełne wyniki narzędzi i stałe numery `t1`, `t2`.
- Godzina przed dwukropkiem nie jest już czytana jako liczba.
- Drugi pomiar na zestawie kontrolnym (`fixtures/pomiar_kontrolny.json`). Cel fałszywych alarmów poniżej 5 % niespełniony, więc krok niczego nie blokuje.

## 0.1.0 (2026-12-25)
- Sprawdzacz bloku `abpm-proof` (`quote`, `calc`, `opinion`), skaner gołych twierdzeń i raport tylko do odczytu dla przebiegu agenta i procesu. Bez tabeli, bez UI i bez zmian w przebiegu procesów.

# A49 compiler: kompilator zachowań (plan 06, etapy 2 i 3)

Obok kroku agenta, który tylko liczy, powstaje program Starlark. Najpierw liczy w cieniu. **Zamiast agenta działa
dopiero, gdy włączy go człowiek.** Agent Budowniczy nie ma narzędzia do włączania i nie dostaje go.

- Ślad: udany krok bez akceptacji, pytań i drogi poprawki (`qualifies`), z danymi strukturalnymi w wyniku
  i bez żadnego wywołania narzędzia. Próby z bliźniaka się nie liczą.
- Program dostaje tylko `params`, `event`, `data`, `field`. Wolnego tekstu nie widzi, bo nie ma na niego strażników.
- Grupa: proces, wersja, krok, wersja agenta i kształt danych.
- Po `compiler.min_traces` śladach AI pisze program. Musi odtworzyć najnowsze ślady w całości, inaczej `rejected`.
- Cień: `guard` (poza zakresem), `match`, `mismatch`, `error`. Rozjazd albo błąd wyłącza program (`broken`).
- Włączenie (`set_active`) po `MIN_MATCHES` zgodnych próbach. Silnik pyta `solve` tylko przy świeżym wejściu do
  kroku bez uwag, tabeli w wyniku i „wyniku od razu”. Agent pracuje, gdy: strażnik nie przepuścił, wypadła kontrola
  losowa (`CONTROL_SHARE`), program zgłosił błąd albo nie oddał wszystkich pól. Kontrola i sprawy spoza zakresu
  dalej trafiają do śladów.
- Wynik programu ma pochodzenie całego przebiegu (`provenance.context`), więc bariera na obce dane nie słabnie.

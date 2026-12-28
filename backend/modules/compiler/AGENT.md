# A49 compiler: kompilator zachowań (plan 06, etap 2)

Obok kroku agenta, który tylko liczy, powstaje program Starlark. **Program nigdy nie wygrywa**: dalej idzie wynik
agenta. Włączenie programów do procesu to etap 3.

- Ślad: udany krok bez akceptacji, pytań i drogi poprawki (`qualifies`), z danymi strukturalnymi w wyniku
  i bez żadnego wywołania narzędzia. Próby z bliźniaka się nie liczą.
- Grupa: proces, wersja, krok i kształt danych wejściowych (`analysis.shape`).
- Po `compiler.min_traces` śladach AI pisze program (przykłady po anonimizacji). Musi odtworzyć najnowsze ślady
  w całości, inaczej `rejected`.
- Cień: strażnik nie przepuścił = `guard` (bez liczenia), inaczej `match` / `mismatch` / `error`. Rozjazd albo błąd
  wyłącza program (`broken`). Nowy powstaje, gdy przybędzie drugie tyle śladów.
- Hak `engine.task_hooks` jest synchroniczny i bez zapytań. Reszta dzieje się po zatwierdzeniu kroku, w tle.
- Poza etapem: kontrola losowa (w cieniu agent i tak liczy każdą sprawę), ustawienie kroku „Tylko agent”.

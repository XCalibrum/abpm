# CHANGELOG: A39 attention

## 0.2.1 (2026-12-30)
- Zadania z decyzją o usunięciu rozstrzyga się po kolei, nie razem.

## 0.2.0 — 2026-12-26
- Poprawka: grupy liczone są tylko z zadań, które oglądający widzi i rozstrzyga, przed limitem przeglądu. Cudze sprawy nie wypierają już własnych.

## 0.1.1 (2026-12-26)
- Sprawy przyjęte przez kogoś innego nie wchodzą do grupy, a przyjęte po podglądzie są pomijane z powodem.
- Grupy zadań pomijają zadania z przebiegów próbnych (bliźniak, A43).

## 0.1.0 (2026-12-25)
- Grupy otwartych zadań tego samego procesu, wersji, kroku, rodzaju i kształtu formularza (`approval`, `review`, `ack`), od 2 zadań.
- Podgląd grupy: część wspólna, różnice między sprawami, strony.
- Odpowiedź zbiorcza dla jawnej listy zadań (najwyżej 100), każde z własną walidacją, zapisem i audytem. Pominięte zadania wracają z powodem.

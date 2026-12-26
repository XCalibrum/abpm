# CHANGELOG A34 quick_actions

## 0.3.0 — 2026-12-26
- Szybka akcja i wyzwalacz rekordu przekazują procesowi pochodzenie rekordu (etykiety, A46).

## 0.2.0 (2026-12-21)
- Wyzwalacze rekordów (migracja `0097`, tabele `object_record_triggers` i `object_record_trigger_runs`): proces startuje
  sam po utworzeniu albo zmianie rekordu (wybór zdarzenia, warunek na polach, pola zmiany, włączanie), w tle po
  zatwierdzeniu zapisu, z ochroną przed pętlą (głębokość 3) i śladem uruchomień z odnośnikiem do przebiegu.

## 0.1.0 (2026-12-17)
- Szybkie akcje obiektów (migracja `0087`, tabela `object_quick_actions`): proces z danymi wejściowymi z pól rekordu,
  stałymi albo samym rekordem, reguła widoczności na polach rekordu, menu i uruchomienie z widoku rekordu.

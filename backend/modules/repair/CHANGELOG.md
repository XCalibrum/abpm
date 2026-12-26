# CHANGELOG — A26 repair

## 0.9.0 — 2026-12-26
- `GET /repair/cases`: `limit`, `offset` i `total` (dotąd lista urywała się na 200 bez śladu).

## 0.8.0 — 2026-12-26
- Agent naprawy startuje z etykietą „obce”, bo polecenie cytuje błąd i dane przebiegu (A46).
- Doktor procesów nie liczy i nie analizuje przebiegów próbnych (bliźniak, A43).

## Niewydane
- Limit tokenów agentów systemowych: Doktor odmawia od razu (429 z powodem), a zadanie naprawy podaje powód braku propozycji AI.

## 0.7.0 — 2026-12-24
- Doktor procesów: werdykt „skrypt” zamienia krok agenta na kod bez tokenów, sprawdzany na dawnych wejściach.
- Doktor procesów: „Sprawdź na historii” próbuje nowe polecenia na dawnych wykonaniach, bez narzędzi i zmian.

## 0.6.0 — 2026-12-24
- Doktor procesów: diagnoza po N udanych przebiegach (próg w Ustawieniach), zmiana tylko w szkicu.

## 0.5.0 — 2026-12-18
- `GET /api/repair/cases` i `GET /api/repair/cases/{id}`: sprawy tylko procesów, które oglądający widzi (administrator wszystkie).

## 0.4.1 — 2026-12-02
- Po odrzuceniu zadania „Wznów proces” poprawka procesu dla startu zdarzenia nadal oferuje „Uruchom” (obok „Zastosuj”). Analiza AI jest widoczna na zatoce jako „Asystent napraw”.

## 0.4.0 — 2026-12-02
- Poprawki trudniejsze niż operacje asystenta: `escalate`, ustawienie `repair.agent_id`, tryb `agent` (agent budujący zmienia tylko szkic), osobne zadanie z różnicą i publikacją po zatwierdzeniu.

## 0.3.0 — 2026-12-02
- Narzędzia XBPM (A21 0.27.0) i UI zadań (F07 0.15.0).

## 0.2.0 — 2026-12-02
- Zadanie `repair_process` (zmiana procesu, tylko dla uprawnienia edycji i publikacji): operacje `trigger_param`, `record_map`, `step_text` sprawdzane przez serwer, zastosowanie do szkicu i publikacja, tryby `run` (wykonaj od nowa), `continue` (kontynuuj przebieg na nowej definicji) i `apply`. Szkic z cudzymi zmianami blokuje zastosowanie.

## 0.1.0 — 2026-12-02
- Nowy moduł: sprawy naprawy (start ze zdarzenia i błąd w kroku), analiza AI poola systemowego z walidacją po stronie serwera, zadanie „Wznów proces” z pewnością per wartość.

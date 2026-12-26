# A45 — presence (kto pracuje nad elementem i co się zmieniło)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy.

## (a) Cel
Sygnał zamiast wspólnego pisania na żywo: „X edytuje” oraz odświeżenie widoku u innych po zmianie.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, core.

## (c) Jak działa
1. Klient co 15 s wysyła puls (`PUT /api/presence/{kind}/{id}`) i dostaje listę innych. Ślad wygasa po 45 s.
   To sygnał, nie blokada. Zostawia go tylko osoba z prawem edycji, widzi każdy, kto widzi element.
2. `watch(model, kind)`: zapis modelu przez ORM stawia znacznik w `element_changes` w tej samej transakcji.
3. `runtime.LiveHub` czyta znaczniki z bazy (działa przy dwóch węzłach) i wysyła `element.changed` w strumieniu
   `/api/live/stream`, tylko osobom z dostępem do elementu.

4. Śledzone i wpięte: proces, zadanie, agent, skill, wiedza, obiekt, strona, szablon formularza. Konflikt zapisu to nie
   ten moduł, tylko `app/core/revision.py` (`guarded`) w routerach modułów.

## (d) Granice
- Nie zna procesów ani zadań: dostęp i śledzone modele wpina `app/wiring.py`.
- Zapisy zbiorcze (`update()`) nie są widziane przez ORM, wołający robi `touch`.

## (e) Testy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/presence`

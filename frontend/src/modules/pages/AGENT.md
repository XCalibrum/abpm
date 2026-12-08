# F12: pages (frontend)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · decyzje: [ADR-002](../../../../docs/adr/ADR-002-baza-obiektow.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Oglądanie stron na danych obiektów (menu Praca) oraz ich budowanie i udostępnianie (Konfiguracja).

## (c) Jak działa
`/pages` i `/pages/:id` to podgląd, `/config/pages`, `/config/pages/:id` i `…/share` to edycja. Dane komponentów liczy serwer.

## (e) Testy
- `cd frontend && npx vitest run src/modules/pages`

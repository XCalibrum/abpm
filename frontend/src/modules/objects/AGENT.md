# F11: objects (frontend)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · decyzje: [ADR-002](../../../../docs/adr/ADR-002-baza-obiektow.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Definiowanie obiektów (typów danych z polami) w Konfiguracji. Widok danych obiektu dochodzi w fazie B.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** design_system, API A22.

## (c) Jak działa
Lista kafelków (`/config/objects`), edycja jako podwidok z breadcrumbem (`/config/objects/:id`). Klucze pól nadaje serwer.

Rekordy pokazuje wspólny `RecordTable` (hiperłącza, zaznaczanie, „Uruchom proces”). Pod rekordem są listy
powiązane (`RelatedRecords`), ich konfiguracja to podwidok `RelatedFormPage`. Start zbiorczy: `BulkBar`.

## (e) Testy
- `cd frontend && npx vitest run src/modules/objects`

# ADR-002: wbudowana baza obiektów i strony

Status: zaakceptowany przez właściciela (2026-11-24, przyjęte rekomendacje z `todo/baza.md`).

## Decyzje

1. **Rekordy**: jedna tabela `object_records` z kolumną JSON `data`. Pola oznaczone „filtrowalne” trafiają dodatkowo
   do tabeli indeksów `object_record_index` (faza B). Obsługiwane bazy: SQLite i PostgreSQL. Bez dynamicznych tabel SQL.
2. **Moduły**: `objects` (A22, definicje i rekordy), `pages` (A23, strony), frontend F11 i F12.
3. **Komponenty strony (v1)**: tabela, karta wartości (KPI), wykres słupkowy/liniowy/kołowy, szczegóły rekordu,
   filtr strony, tekst Markdown.
4. **Dostęp**: dostęp do strony daje odczyt danych pokazanych na stronie (tylko pola użyte w komponentach).
   Edycja obiektów to osobne uprawnienie `object.manage`.
5. **Limity**: 50 pól na obiekt, 100 tys. rekordów na obiekt, 30 komponentów na stronie, 200 obiektów.
6. **Audyt**: zmiany definicji i rekordów w audycie (`object.*`). Rekordy usuwane miękko (kolumna `deleted_at`).
7. **Zmiany definicji**: dodawanie pól tak. Zmiana typu tylko na zgodny (tekst ↔ tekst wielolinijkowy, liczba → tekst,
   wybór → tekst). Usunięcie pola ukrywa dane, nie kasuje ich z rekordów. Klucz pola jest stały po zapisie.

## Konsekwencje

- Definicje obiektów mają wersje (`object_def_versions`), rekord zapamiętuje wersję definicji, z którą powstał.
- Nowe zakresy Budowniczego ABPM: `objects` (faza A) i `pages` (faza C).

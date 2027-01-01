# CHANGELOG — A12 knowledge

## 0.2.3 (2027-01-01)
- `rebuild_search`: indeks słów od nowa po przeniesieniu danych do SQLite.

## 0.2.2 (2026-12-28)
- Poprawka: indeks wyszukiwania powstaje ponownie, gdy transakcja z jego pierwszym użyciem się nie udała (wcześniej zapis pamięci zwracał błąd do restartu).

## 0.2.1 — 2026-12-27
- Porównanie migracji z modelami pomija tabele i indeksy wyszukiwania w przebiegach.

## 0.2.0
- Indeks FTS5 (`memory_fts`), abstrakcja `MemoryStore`, stronicowanie kursorem (`next_cursor`), migracja 0019.

## 0.1.0 — 2026-11-23
- Pierwsza wersja: pamięć agenta po zadaniu, narzędzia MCP `memory_search`/`memory_save`, tryb zapominalski, anonimizacja, API podglądu. Migracja `0016`.

# A12 — knowledge (pamięć agentów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (wiązanie z serwerem MCP wg ADR D6; wyszukiwanie wektorowe — druga faza, ADR D5).

## (a) Cel
Agent uczy się na poprzednich zadaniach: po zadaniu zapisuje, co robił i jak rozwiązał, a przed następnym przeszukuje pamięć.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A08, A09, A10, A13, core.

## (c) Jak działa
1. Tryb agenta (`memory_mode`): `remember` — po udanym uruchomieniu hak `collector` zapisuje wpis `run` („Zadanie: …
   Wynik: …”, jedno uruchomienie = jeden wpis); `forget` („zapominalski”) — nic nie zapisuje i nie dostaje narzędzi pamięci.
2. Narzędzia MCP XBPM `memory_search(query, limit)` i `memory_save(text, title)`: runtime (A09) dodaje je do przepustki,
   `--allowedTools` i promptu systemowego dla agentów pamiętających (`RunManager.builtin_providers` ← `tools_for`).
3. Każdy zapis przechodzi przez `redact_text` (sekrety), a przy opcji agenta `anonymize` — przez anonimizator (A13).
4. Wyszukiwanie: indeks SQLite FTS5 (`store.py`, `MemoryStore` — wektory podmienią implementację bez zmiany API),
   słowa jako prefiksy skróconych rdzeni, ranking bm25 (tytuł×3); poza SQLite — zapas w postaci LIKE/punktacji.
   Tabela `memory_fts` powstaje w migracji 0019 (z uzupełnieniem starych wpisów) lub przy pierwszym użyciu.
   Pamięć jednego agenta jest niewidoczna dla innych.
5. API: podgląd (`q`, `limit` ≤ 100, `cursor` → `next_cursor`, klucz `created_at + id`), notatka ręczna, usunięcie wpisu, wyczyszczenie (zarządzanie: `agent.manage`).

## (d) Granice
- Brak wektorów (druga faza; `MemoryStore` gotowy), inicjalizacji pamięci ze źródeł (Jira, Confluence, repo — Faza 5, A18), narzędzia `process.context`.
- Pamięć jest per agent, nie per proces.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/knowledge modules/anonymizer`

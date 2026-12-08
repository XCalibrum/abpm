# F09 — memory (pamięć i historia pracy agenta)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Podgląd agenta (Faza 4 p.18): na czym pracował i jak rozwiązał problem — wpisy zapisane po jego zadaniach — oraz
zarządzanie pamięcią (notatka, usunięcie, wyczyszczenie).

## (b) Kontrakt
**provides:** `MemoryCard` (osadzona w `AgentPage`). **requires:** design_system, A12.

## (c) Jak działa
1. Wpisy najnowsze pierwsze, 20 na stronę („Pokaż kolejne”), szukanie po tytule i treści (opóźnione 250 ms).
2. Wpis rozwija się (`details`) i pokazuje „Zadanie / Wynik” jako Markdown; „Usuń wpis” bez okna, „Wyczyść pamięć” z potwierdzeniem.
3. Historia pracy: „Usuń wpis” przy zakończonym uruchomieniu (`DELETE /runs/{id}`, trwającego nie da się usunąć).
4. Agent zapominalski: informacja, że nie zapisuje nowych wpisów (istniejące można przeglądać i usunąć).

## (d) Granice
- Nie zmienia trybu pamięci ani anonimizacji (to karta „Szczegóły” agenta).

## (e) Testy
- `cd frontend && npx vitest run src/modules/memory`

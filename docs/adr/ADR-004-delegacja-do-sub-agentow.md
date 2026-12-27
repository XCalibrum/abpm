# ADR-004: delegacja zadań do sub-agentów

Status: zaakceptowany (2026-11-25, `todo/agentowo.md`, rekomendacje z planu).

## Decyzje

1. **Delegacja to zwykły przebieg.** Agent z `sub_agents` dostaje wbudowane narzędzia MCP `delegate_to_agent`
   i `list_sub_agents`. Sub-agent działa jako osobny `AgentRun` z `parent_run_id` i `depth`, z własnymi
   zdarzeniami, kosztem i audytem. Działa na każdym wykonawcy, bo wszyscy używają MCP przez `mcp_gateway`.
2. **Sloty.** Rodzic trzyma slot z `runtime.max_parallel_runs` i czeka na dziecko, więc dziecko omija kolejkę.
   Inaczej `max_parallel_runs = 1` kończyłoby się zakleszczeniem. Rodzic i dzieci mogą chwilowo przekroczyć limit puli.
3. **Wersja sub-agenta.** Dziecko startuje z aktualną wersją agenta (agenci nie mają szkicu, ADR-003 pkt 6),
   a przebieg zapisuje przypiętą `agent_version`.
4. **Limity.** `runtime.max_delegation_depth` (domyślnie 3) i `runtime.max_delegations_per_run` (domyślnie 20),
   zmienne w Ustawieniach. Po przekroczeniu narzędzie zwraca czytelny błąd widoczny dla agenta.
5. **Cykle i usuwanie.** Zapis agenta odrzuca samego siebie i cykle (także pośrednie). Agent użyty jako sub-agent
   nie da się usunąć, dopóki nikt go nie odepnie (409).
6. **Przerwanie i czas.** Przerwanie rodzica przerywa żywe dzieci. Zakończenie rodzica (także po limicie czasu)
   przerywa dzieci, więc limit czasu rodzica obejmuje całą delegację. Po restarcie osierocone przebiegi
   dostają `failed` jak wszystkie aktywne.
7. **Widoczność.** Rodzic zapisuje dwa zdarzenia `delegation` na jedną delegację (start, koniec) z `child_run_id`.
   `GET /runs/{id}` zwraca `sub_agents` (liczba przebiegów, koszt i tury całego poddrzewa). Lista przebiegów
   domyślnie pomija dzieci (`include_children=true` je pokazuje).
8. **Czas wywołania narzędzia.** Claude CLI dostaje `MCP_TOOL_TIMEOUT` równe limitowi uruchomienia.

## Konsekwencje

- Migracja `0042` (`parent_run_id`, `depth`, `delegation_task`).
- Delegacja do sub-agenta blokuje rodzica do końca pracy dziecka. Równolegle działa tylko rozwidlenie (`fork_self`,
  2026-12-27): kopie tego samego agenta z jego rozmową, bez nowych uprawnień, w tych samych limitach.

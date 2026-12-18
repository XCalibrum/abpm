# A33 — local_commands (komendy lokalne dla agentów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Administrator definiuje listę komend lokalnych (np. `sf org list`), które agent może uruchomić bez ogólnego narzędzia
Bash. Każda włączona komenda jest wbudowanym narzędziem wybieranym w skillu jako `cmd:<id>`.

## (b) Kontrakt
**provides:** `CommandSpec`, `Param`, `list_commands`, `get`, `save`, `parse`, `existing_ids`, `run`, `build_argv`,
`describe_tool`, `tool_name`, `skill_ref`, encja `LocalCommand`; API `/api/local-commands` (lista dla wszystkich bez
szczegółów uruchomienia, zmiany i próba tylko z `command.manage`, czyli administrator).
**requires:** A03, A04, core · narzędzie MCP: `app/command_tools.py` (`tools_for`, `dynamic_tools`).

## (c) Jak działa
1. Wpis: `id` (slug), nazwa, opis dla modelu, `executable`, szablon `args` z `{param}`, `params` (wzorzec albo lista
   wartości, domyślna wartość, wymagany), `cwd`, `timeout_s`, `max_output_kb`, `env`, `enabled`.
2. Uruchomienie: `subprocess.run` w wątku, bez powłoki, stdin zamknięty, stdout i stderr razem, limit czasu i wyjścia.
   Środowisko wycięte do `KEEP_ENV` (bez sekretów XBPM) plus `env` wpisu.
3. Parametry: wartość nie może zaczynać się od `-` (chyba że z listy `choices`), domyślny wzorzec `[\w@.,:/=+ \\-]*`.
   `.ps1`, `.vbs`, `.js` odrzucone, `.cmd` i `.bat` tylko z prostymi argumentami.
4. Agent: `cmd:<id>` w `builtin_tools` skilla → przepustka MCP dostaje `cmd_<id>`, definicja czytana z bazy przy
   każdym żądaniu (`mcp_dynamic` w kontenerze). Limit 30 wywołań na przebieg, audyt `local_command.agent_run`
   (kod wyjścia i czas, bez treści).
5. Usunięta albo wyłączona komenda znika z narzędzi, wpis `cmd:<id>` w skillu zostaje martwy.
6. Eksport i import przez moduł transfer (A24): `export_spec` bez `enabled`, `save(..., commit=False, action=...)` dla importu paczki w punkcie zapisu.

## Przykład (zmyślone dane)
```json
{"id": "sf_org_list", "name": "Lista organizacji Salesforce", "description": "Wypisuje zalogowane organizacje.",
 "executable": "sf", "args": ["org", "list"], "timeout_s": 60}
```
Z parametrem: `"args": ["org", "display", "--target-org", "{alias}"]`, `"params": [{"name": "alias", "pattern": "[A-Za-z0-9_-]{1,40}"}]`.
Na Windows `sf` to `sf.cmd`: dozwolone, ale tylko z prostymi argumentami (litery, cyfry, `_.:@/=,+-`). Logowanie (`sf org login`) robi administrator
na koncie, na którym działa API: komenda dziedziczy `HOME`/`USERPROFILE`.

## (d) Granice
- Nie definiuje komend nikt poza administratorem (też agent-konstruktor: Budowniczy tylko wybiera `cmd:<id>` w skillu).
- Nie przyjmuje stdin ani nie uruchamia powłoki. Konto systemowe programu to konto procesu API.

## (e) Testy
`cd backend && .venv/Scripts/python -m pytest modules/local_commands`

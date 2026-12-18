# A05 — settings (ustawienia systemowe, status Claude CLI)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja — xbpm `modules/settings` (`registry.py`,
`service.py`, `router.py`, model `SystemSetting`); zmiany: nowe klucze XBPM, rodzaj `path`,
flaga `advanced` zamiast `public`, bez limitu zapytań; nowy plik `claude_cli.py`.

## (a) Cel
Ustawienia systemu (domyślny model, limity uruchomień, ścieżka CLI) i wykrycie Claude CLI
(wersja, stan logowania) — warunek uruchamiania agentów (ADR-001 D3).

## (b) Kontrakt
**provides**
- `REGISTRY`, `SettingDef`, `get_def`; klucze: `DEFAULT_MODEL` (`agents.default_model`),
  `MAX_PARALLEL_RUNS`, `RUN_TIMEOUT_MINUTES`, `CLAUDE_CLI_PATH`; `MODELS` (aliasy `claude --model`)
- `get_value(session, key)`, `list_items(session)`, `put(session, key, value, user_id=…, username=…)`
- `locate(configured) -> str | None`, `detect(configured, runner=…) -> CliStatus`
- encja `SystemSetting`
- `detect_copilot`, `locate_copilot`, `list_copilot_models`; `detect_cursor`, `locate_cursor`, `list_cursor_models`, `cursor_executable`, `CURSOR_CLI_PATH`, `CURSOR_DEFAULT_MODEL`; klucze `COPILOT_CLI_PATH`, `COPILOT_DEFAULT_MODEL`, `DEFAULT_RUNTIME`, `RUNTIMES`
- API: `GET /api/settings`, `PUT /api/settings/{key}` (`settings.manage`), `GET /api/settings/claude-cli`, `GET /api/settings/copilot-cli`, `GET /api/settings/cursor-cli`, `GET /api/settings/public` (bez logowania: styl graficzny `ui.look`)

**requires:** core (db, errors), A04 audit · **api_requires:** A03

## (c) Jak działa
1. Wartość = zapis w `system_settings` albo domyślna z rejestru (uszkodzony zapis → domyślna).
2. Zmiana: walidacja typu i zakresu, wpis audytu `settings.update` (przed/po).
3. Ścieżka CLI musi wskazywać plik `claude`/`claude.exe`/`claude.cmd` — ustawienie nie uruchomi
   innego programu.
4. `detect`: `claude --version`, potem `claude auth status --json`; z wyniku tylko `loggedIn`,
   `authMethod`, `subscriptionType` (bez e-maila i organizacji). Brak/niezalogowane CLI →
   `problem` z poleceniem, co zrobić.
5. CLI uruchamiane przez `subprocess.run` w wątku (uvicorn `--reload` na Windows nie obsługuje
   procesów potomnych w pętli asyncio) — ten sam wzorzec obowiązuje A09.

## (d) Granice — czego moduł NIE robi
- Nie uruchamia agentów (A09) i nie loguje CLI — tylko raportuje stan.
- Preferencje przeglądarki (motyw, widok zaawansowany) nie są ustawieniami systemowymi.

## (e) Kryteria akceptacji i testy
- [x] rejestr waliduje typy, zakresy i ścieżkę CLI
- [x] API: lista z domyślnymi, zapis z audytem, błędy ludzkie (422/404)
- [x] wykrywanie: gotowe / niezalogowane / brak odpowiedzi / brak pliku / brak instalacji (podstawiony runner)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/settings`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.5; ADR-001 D2, D3

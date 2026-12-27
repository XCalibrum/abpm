# A09 — runtime (wykonawca agentów, Claude CLI)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.31.0 · **Źródło:** nowy (wzór limitów: xbpm `ai/transport.py`).

## (a) Cel
Uruchomienie agenta z jego konfiguracji (A10) przez Claude CLI, Copilot CLI, Cursor CLI albo OpenHands
(modele z API zgodnego z OpenAI): strumień zdarzeń, przerwanie, limity, izolacja i audyt (ADR-001 D2–D4).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A05, A07, A08, A10, core.

## (c) Jak działa
0. Stały katalog agenta (`agent_home`): `<data_dir>/agents/<id agenta>/` z `wiedza/`, `skrypty/` i `INDEKS.md`, wspólny dla wszystkich uruchomień tego agenta. Dostają go agenci z narzędziami Read/Write/Edit/Bash jako `--add-dir`. W OpenHands (`openai-compatible`) to katalog odczytu, a agent z Write/Edit ma w nim też zapis (`write_dirs` w straży ścieżek `openhands_worker/guard.py`). Prompt mówi, że wiedzę i skrypty do ponownego użycia zapisują tam, a wyniki zadania w katalogu przebiegu.
1. `start` zapisuje `AgentRun` (queued, przypięta wersja agenta) i uruchamia zadanie w tle;
   pula `runtime.max_parallel_runs` (Ustawienia) — nadmiar czeka jako `queued`.
2. Przygotowanie: prompt systemowy z bloczków, model (agent albo domyślny), przepustka MCP
   z narzędziami agenta,    serwery zewnętrzne (`client_config`; także wymagane przez wybrane skille), `--allowedTools` =
   wbudowane + `mcp__abpm__<narzędzie>` + `mcp__<serwer>[__<narzędzie>]`. Konfiguracja MCP
   (token, sekrety env) i prompt systemowy w `<data_dir>/run-secrets/<run>.json|.prompt.md`, poza katalogiem
   roboczym. Pliki znikają po pierwszym wierszu wyjścia CLI (`startup_files`), przepustka żyje tyle, co limit czasu
   przebiegu plus 10 minut, `recover()` unieważnia przepustki przerwanych przebiegów.
3. CLI: `-p`, prompt na stdin, prompt systemowy z pliku, `--restricted` (pliki tylko w katalogu roboczym + `--add-dir`
   z wiedzy, wiedza z regułą zakazu zapisu w `--settings`), `--tools` = tylko wybrane grupy, `--strict-mcp-config`,
   `--permission-prompts none`; rozmowa: `--session-id` przy pierwszej wiadomości, potem `--resume`.
   Środowisko z listy dozwolonych (`app.core.child_env`), nakładka `.cmd` zamieniana na `node <skrypt>` (`app.core.launcher`).
   Copilot: własny `COPILOT_HOME` w `<data_dir>/copilot` (`prepare_home`).
4. Zdarzenia: `session`, `tool_use`, `tool_result`, `text`, `result` zapisywane (`RunEvent`,
   przez `redact`), `text_delta` tylko na żywo; SSE `GET /runs/{id}/stream` = zapisane + na żywo + `status`.
5. Koniec zawsze: unieważnienie przepustki, wynik/koszt/tury, audyt `agent.run`, haki `post_run`.
   Zużycie AI (`usage.py`, tabela `ai_usage`): wiersz przy starcie przebiegu (źródło: `chat`, `page` gdy rozmowa jest
   na stronie, `builder` gdy agent ma zakres budowania w XBPM, `process`, `agent`, `repair`, delegacja dziedziczy po
   rodzicu, proces z `process_runs`), liczby z wyniku CLI na końcu (tokeny, `total_cost_usd`, tury, czas wykonania).
   Krótkie zapytania (`complete`) zapisują wiersz ze źródłem `assist`, `repair` albo `process`. Statystyki tylko dla
   administratora: `usage_stats.py`, `GET /api/usage/summary|groups|calls|models`, ekran „Wykorzystanie AI” (`/usage`).
   Limity tokenów (`limits.py`) liczą się z `ai_usage`: przebiegi i krótkie zapytania, bez odczytu z pamięci podręcznej.
   `complete` po przekroczeniu zgłasza `LimitExceeded`, inne porażki dają pusty tekst. Praca `repair` i bez `owner_id`
   należy do limitu systemowego, więc wołający podaje właściciela, gdy go zna.
   Błędy dla człowieka: brak/niezalogowane CLI (z A05), limit czasu, przerwanie, błąd agenta.
6. Delegacja ([ADR-004](../../../docs/adr/ADR-004-delegacja-do-sub-agentow.md)): agent z `sub_agents` ma narzędzia
   `delegate_to_agent` i `list_sub_agents`. Sub-agent to osobny przebieg z `parent_run_id` i `depth`, omija kolejkę,
   jest przerywany razem z rodzicem. Limity głębokości i liczby delegacji są w Ustawieniach.
   Czat czyta zlecenia przez `delegation_view.py` (stan z `agent_runs`, nie ze zdarzeń).
   **Rozwidlenie** (`fork_self`, ustawienie `runtime.fork_enabled`, tylko Claude CLI): kopia to przebieg z `forked_from`,
   CLI dostaje `--resume <sesja rodzica> --fork-session`, więc zna całą rozmowę i korzysta z jego pamięci podręcznej.
   Ta sama wersja agenta, katalog roboczy i narzędzia. Kopie startują falami w ramach puli, liczą się do limitu
   delegacji, nie rozwidlają się dalej, nie zapisują pamięci agenta i nie zbierają plików (robi to rodzic).
   Sesje leżą na dysku węzła, więc kopia musi powstać na tym samym komputerze co rodzic.
7. Strumień na żywo (`live.py`, `GET /api/live/stream`): SSE z migawką i zdarzeniami `run.queued|started|speak|thinking|tool_use|tool_result|delegated|finished`.
   Tylko metadane (nigdy prompt, wynik, delty ani `input` narzędzi). Administrator widzi wszystko, reszta swoje (`owner_id`).
   Pętla uzgadniania co 2 s z bazą (drugi węzeł klastra, zgubione zdarzenia), przy pustej sali co 30 s
   (`IDLE_RECONCILE_S`, nowy przebieg na węźle wraca do 2 s). Nasłuch nie woła modelu ani CLI, zero tokenów, limit 5 strumieni na użytkownika (429),
   ramka `bye` przy zamknięciu węzła, kolejka subskrybenta 1000 (przepełnienie zrywa tylko jego połączenie).
8. Proces w wątku; przerwanie i limit czasu zamykają całe drzewo procesów (taskkill / killpg).
9. `openai-compatible` (`openhands.py`): serwer modelu (OpenAI, Ollama, vLLM…) daje tylko adres API z Ustawień, a pętlę
   agenta prowadzi OpenHands SDK w osobnym procesie `backend/openhands_worker/worker.py` (Python z `backend/.venv-openhands`,
   wersje w `openhands_worker/requirements.txt`, gotowość w `GET /api/settings/openhands`). Plik zadania (model, adres,
   klucz z poświadczenia, prompt, katalogi, narzędzia, serwery MCP, dozwolone narzędzia) w `run-secrets`, usuwany po
   przebiegu. Proces zwraca linie `{"kind", "data"}` w kształcie zdarzeń XBPM. Grupy narzędzi: odczyt plików → `file_editor`
   (podgląd), `glob`, `grep`, zapis plików → `file_editor`, polecenia systemowe → `terminal` (PowerShell na Windows).
   Narzędzia MCP spoza listy agenta nie trafiają do modelu (`filter_tools_regex`). Rozmowy: `<data_dir>/sessions/openhands`
   (`conversation_id` z `session_id`). Limit kroków `runtime.openhands_max_iterations`. Testy procesu roboczego:
   `cd backend && .venv-openhands/Scripts/python -m pytest openhands_worker`.

10. **Pochodzenie danych** (`provenance.py`): `agent_runs.taint` to najgorsze z tego, co agent dotąd przeczytał, i tylko się
   pogarsza. Startową etykietę podaje wołający (`start(taint=)`), dochodzi rodzic i wcześniejsza tura sesji.
   `outside.py` ogląda w strumieniu narzędzia, które omijają bramę MCP (wbudowane CLI, zewnętrzne serwery). Widać je
   dopiero po decyzji agenta, więc nie da się tu niczego zatrzymać.

## (d) Granice — czego moduł NIE robi
- Rozmowy i załączniki (A11), artefakty (A17), procesy (A15).
- `copilot-cli` (`copilot_cli.py`): GitHub Copilot CLI w trybie `-p --output-format json`; sesja = `--session-id`, prompt systemowy dopisany na początku wiadomości. Izolacja SŁABSZA niż w Claude CLI: `--allow-all-tools` (wymóg trybu `-p`) + `--deny-tool=shell|write|url|read` dla grup spoza wyboru agenta, `--disable-builtin-mcps`, serwery MCP z pliku XBPM (z `tools`); serwery z `~/.copilot/mcp-config.json` użytkownika serwera mogą się załadować. Parser JSONL pisany wg dokumentacji CLI 1.0.x i testowany na przykładach — nie weryfikowany na zalogowanym CLI.
- `cursor-cli` (`cursor_cli.py`): Cursor CLI (`cursor-agent --print --output-format stream-json --force`); identyfikator czatu nadaje CLI, więc zapamiętujemy go pod sesją XBPM (`<data_dir>/cursor/chats`) i wznawiamy `--resume`; prompt systemowy dopisany na początku wiadomości. Izolacja SŁABSZA niż w Claude CLI: reguły `deny` w `.cursor/cli.json` katalogu roboczego dla grup spoza wyboru agenta (`Shell`, `Write`, `Read`, `WebFetch`), serwery MCP z `.cursor/mcp.json` (kasowany po przebiegu, zamknięty dla odczytu), globalne MCP użytkownika serwera też się ładuje. Uruchamiany jako `node index.js` z katalogu `versions/` instalatora (`settings.cursor_executable`). Parser wg dokumentacji formatu `stream-json`, niezweryfikowany na zalogowanym CLI (konto testowe bez limitu).
- Katalog modeli (`catalog.py`, `GET /api/models`): lista do wyboru modelu agenta i domyślnego (Claude, Copilot, OpenAI).
- `openai-compatible` przez OpenHands ma izolację SŁABSZĄ niż Claude CLI. Narzędzia plikowe pilnuje straż ścieżek
  (`openhands_worker/guard.py`: zapis tylko w katalogu roboczym i tylko z grupą zapisu, odczyt także w katalogach wiedzy),
  ale polecenia systemowe startują w katalogu roboczym bez ograniczenia dostępu do dysku. Grupa „Internet” nie ma
  odpowiednika. `pause()` SDK czeka do końca polecenia, więc przerwanie zabija drzewo procesów. Izolacja w Dockerze
  (`DockerWorkspace`) to późniejsza opcja. Brak venv = błąd `runs.openhands_not_ready` z poleceniem instalacji.
- Lekka pętla `/chat/completions` (`openai_compat.py`) służy już tylko `complete()` (krótkie zapytania bez narzędzi).
- Przerwane przez restart serwera uruchomienia nie są wznawiane (oznaczane jako `failed`).


## (e) Kryteria akceptacji i testy
- [x] parser na nagranych strumieniach (narzędzie MCP, kontynuacja, niedozwolone narzędzie)
- [x] argumenty: izolacja, brak pomijania zgód, `--session-id`/`--resume`
- [x] uruchomienie na atrapie CLI: wynik, zdarzenia, audyt, przepustka unieważniona, plik MCP poza katalogiem i usunięty
- [x] błąd bez sekretów, przerwanie, limit czasu, kolejka przy limicie, SSE z deltami, odzyskiwanie po restarcie
- [x] OpenHands na atrapie procesu roboczego (`tests/fake_openhands.py`): plik zadania poza katalogiem i usunięty, przepustka,
  audyt, błąd, brak gotowości, przerwanie, kontynuacja. Proces roboczy: mapowanie zdarzeń SDK, straż ścieżek, filtr MCP
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/runtime`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 2 p.9; ADR-001 D2–D4; ryzyka „Claude CLI jako backend”, „bezpieczeństwo agentów”

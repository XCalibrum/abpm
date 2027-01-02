# CHANGELOG — A05 settings

## 0.36.0 (2027-01-02)
- Ustawienia `ui.page_photo` i `ui.canvas_photo`: fotorealistyczne style stron i schematu procesu, widoczne przed zalogowaniem.

## 0.35.0 (2027-01-02)
- Ustawienie `ui.look_photo`: fotorealistyczne grafiki w motywie, widoczne też przed zalogowaniem.

## 0.34.0 (2027-01-01)
- Ustawienie `services.catalog_commands`: zmienione polecenia listy tabel i kolumn (`<system>/<polecenie>` i treść).

## 0.33.0 (2027-01-01)
- Ustawienie `ui.page_style`: styl graficzny wszystkich stron (zwykły, aurora, szkic, neon, gazeta, bryły), także w `GET /api/settings/public` jako `page_style`.

## 0.32.0 (2027-01-01)
- Rodzaj ustawienia `texts` (nazwa i tekst) oraz `services.query_guides`.

## 0.31.0 (2027-01-01)
- Postać w tekstach nazywa się „maskotka” (dawniej „ośmiornica”), bo zależy od stylu.

## 0.30.0 (2027-01-01)
- `ui.look` przyjmuje `christmas`.

## 0.29.0 (2027-01-01)
- `ui.look` przyjmuje `cats` i `dogs`.

## 0.28.0 (2026-12-31)
- `ui.look` przyjmuje `volcano`, `space`, `dungeon`, `elves`.

## 0.27.0 (2026-12-31)
- `ui.look` przyjmuje `egypt`.

## 0.26.0 (2026-12-30)
- `immunity.barrier` domyślnie `warn`: bariera na obce dane zapisuje, co by zatrzymała, i nie blokuje.

## 0.25.0 (2026-12-30)
- `ui.look` przyjmuje `penguins`.

## 0.24.0 (2026-12-29)
- Ustawienia `pages.helper_runtime`, `pages.helper_model`, `pages.helper_effort` (pomocnik stron, puste = jak Asystent AI).

## 0.23.0 (2026-12-29)
- Ustawienia `pages.style_runtime`, `pages.style_model`, `pages.style_effort` (agent od stylów stron, puste = jak Asystent AI).

## 0.22.0 (2026-12-29)
- Ustawienie `ui.canvas_direction` (vertical, horizontal), także w `GET /settings/public` (`direction`).

## 0.21.0 (2026-12-29)
- Ustawienie `ui.canvas_style` (standard, neutral, neurolink), także w `GET /settings/public` (`canvas`).

## 0.20.0 (2026-12-28)
- Ustawienia `relations.agent_enabled` (domyślnie wyłączone), `agent_runtime`, `agent_model`, `agent_per_round`, `agent_daily_limit`.

## 0.19.0 — 2026-12-28
- Ustawienia `compiler.enabled` (domyślnie wyłączone) i `compiler.min_traces`.

## 0.18.0 — 2026-12-27
- Ustawienie `runtime.fork_enabled` (domyślnie wyłączone).

## 0.17.0 — 2026-12-27
- Ustawienie `immunity.barrier`: `off` (domyślnie), `warn`, `block`.

## 0.16.0 — 2026-12-26
- Ustawienie `twin.enabled` (bliźniak procesu), domyślnie wyłączone, na razie bez przełącznika w UI.

## 0.15.0 — 2026-12-24
- Ustawienie `processes.doctor_after_runs`.

## Niewydane
- `library.max_file_mb` (domyślnie 25) i `library.retention_days` (domyślnie 365, 0 = bez limitu) dla biblioteki plików.
- `packs.online` (domyślnie wyłączone): czy XBPM może pobierać katalog gotowych paczek z portalu Calibrum.
- `runtime.max_parallel_runs` do 100 (było 10): po ADR-005 to limit dla całego klastra, więc przy kilku węzłach potrzeba więcej.
- Rodzaj `urls` (adresy po jednym w wierszu, walidacja przy zapisie, `url_lines`). Ustawienia API zewnętrznego `external_api.enabled`, `.bridge`, `.web_url`, `.cors_origins`, `.redirects.xbpm-outlook|xbpm-gmail|xbpm-salesforce`.
- Ustawienia rodzaju `path` (ścieżki CLI) zmienia tylko osoba z `server.execute`. Ścieżka w katalogu danych XBPM jest odrzucana.

## 0.13.0 — 2026-12-14
- `triggers.bridge_enabled` i `triggers.bridge_url`: most dla wyzwalaczy z internetu (karta w zakładce System).

## 0.13.0 (2026-12-09)
- Rodzaj ustawienia `longtext` (do 4000 znaków) i ustawienie `agents.graphics_style` ze stylem grafik i wykresów.

## 0.12.0 — 2026-12-08
- Ustawienie `runtime.openai_context_size` (0 to domyślny serwera, tylko Ollama).

## 0.11.0 — 2026-12-02
- Wygląd ośmiornicy per wykonawca: `ui.octopus.<runtime>.accessory` (none, glasses, hat, headphones, bowtie) i `ui.octopus.<runtime>.eyes` (normal, sleepy, star).

## 0.5.0 — 2026-12-02
- Ustawienie `repair.enabled` (Asystent napraw, domyślnie włączony).

## 0.10.0 — 2026-12-01
- Asystent AI i AI poola systemowego wybierają wykonawcę i model wprost zamiast agenta: `runtime.assist_runtime` (domyślnie `claude-cli`) i `runtime.assist_model` (domyślnie `haiku`), `processes.system_runtime` (puste = jak Asystent AI) i `processes.system_model`. Pusty model = model domyślny wykonawcy. Usunięte `runtime.assist_agent_id` i `processes.system_agent_id`.

## 0.9.0 — 2026-12-01
- Ustawienie `processes.system_agent_id` („AI poola systemowego”): agent, którego wykonawca i model prowadzą pracę AI poola systemowego w przebiegu procesu. Puste albo usunięty agent = Asystent AI.

## 0.8.0 — 2026-11-30
- Ustawienie `runtime.assist_agent_id`: agent, którego wykonawca i model obsługują krótkie zapytania do AI (`complete()`: asystent pól, podpowiedzi). Puste albo usunięty agent = dotychczasowe haiku.

## 0.7.0 — 2026-11-28
- Ustawienie `objects.embedding_model` (model osadzeń, puste = wyszukiwanie po słowach).

## 0.6.0 — 2026-11-26
- `GET /api/settings/openhands`: gotowość OpenHands (Python z `backend/.venv-openhands`, zgodne wersje `openhands-sdk` i `openhands-tools`). Nowe ustawienia `runtime.openhands_python` (pusta = venv w backendzie) i `runtime.openhands_max_iterations` (domyślnie 50).

## 0.5.1 — 2026-11-26
- „Claude CLI nie odpowiada” podaje przyczynę: treść błędu procesu (stderr), wyjątek przy uruchomieniu (np. `PermissionError`) albo przekroczony czas. Wcześniej przyczyna ginęła i nie dało się odróżnić braku instalacji od zablokowanego uruchamiania procesów.

## 0.5.0 — 2026-11-25
- Ustawienia `runtime.max_delegation_depth` (domyślnie 3) i `runtime.max_delegations_per_run` (domyślnie 20) dla delegacji do sub-agentów.

## 0.4.0 — 2026-11-23
- Ustawienie `processes.default_error_process_id` (domyślny proces obsługi błędów).

## 0.3.0 — 2026-11-24
- GitHub Copilot CLI: `copilot_cli.py` (`locate`, `detect`, `list_models` z `copilot help config`), `GET /api/settings/copilot-cli`; logowanie rozpoznawane po tokenie w środowisku albo koncie w `~/.copilot/config.json`.
- Ustawienia `runtime.copilot_cli_path`, `runtime.copilot_default_model`, `agents.default_runtime`; `SettingDef.exe_names` (nazwy pliku dozwolone dla ścieżki CLI).

## 0.2.0 — 2026-11-24
- Ustawienie `ui.live_agent_log` (log pracy agenta na żywo na stronie przebiegu).

## 0.1.0 — 2026-11-22
- Rejestr ustawień z xbpm M77: domyślny model, równoległe uruchomienia, limit czasu, ścieżka CLI.
- Wykrywanie Claude CLI (`detect`, `GET /api/settings/claude-cli`). Migracja `0002_settings`.

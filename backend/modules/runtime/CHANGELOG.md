# CHANGELOG — A09 runtime

## 0.39.0 (2027-01-01)
- Asystent AI podaje powód, gdy model nie odpowiada.

## 0.38.0 (2026-12-30)
- Przebieg z obcą treścią nie dostaje powłoki. Claude CLI, który zaczyna bez obcej treści, dostaje hak `PreToolUse` (`shell_hook.py`), który blokuje powłokę po jej przeczytaniu. Inni wykonawcy tracą powłokę, gdy mają WWW albo zewnętrzne MCP, a bez nich nie dostają obcych wyników z bramy.

## 0.37.0 (2026-12-30)
- `complete(effort=...)`. Wysiłek `none` w API zgodnym z OpenAI wyłącza myślenie modelu (Ollama: `think: false`).

## 0.36.0 (2026-12-29)
- Cel `page` w wyborze wykonawcy, modelu i wysiłku (pomocnik stron).

## 0.35.0
- Krótkie zapytania: cel `style` (agent od stylów stron) z własnym wykonawcą, modelem i wysiłkiem, źródło zużycia `page_style`.

## 0.34.1
- Źródło zużycia `relations` (agent powiązań wiedzy).

## 0.34.0
- `lineage(sessionmaker, run_id)`: przebiegi, których treść zna dany przebieg (rodzice, wcześniejsze tury rozmowy).

## 0.33.0
- Serwery MCP dodatków: przebieg dostaje ich narzędzia w bramie XBPM (przypięte na starcie). `RunManager.start(depth=...)` dla przebiegów zleconych przez narzędzie dodatku.

## 0.32.1
- Przebieg agenta pomija serwery MCP zablokowane przez `mcp_blocked`.

## 0.32.0 — 2026-12-27
- Narzędzie `fork_self` (tylko Claude CLI, ustawienie `runtime.fork_enabled`, domyślnie wyłączone): równoległe kopie agenta z jego rozmową, falami w ramach puli, przerywane razem z rodzicem. `RunSpec.fork_from`, `agent_runs.forked_from` (migracja 0125), `RunContext.fork`.

## 0.32.0 — 2026-12-27
- Przy barierze w trybie `block` przebieg ze skażeniem albo ze źródłem z zewnątrz rusza bez Bash, Write, Edit, WebFetch, WebSearch i zewnętrznych serwerów MCP (`agent_runs.barrier`). Copilot i Cursor są wtedy odrzucane (`runs.barrier_runtime`).
- `Restriction` i `restriction_providers`: przebieg może dostać tylko narzędzia odczytu i inny model (punkty kontrolne).

## 0.31.0 — 2026-12-27
- `GET /api/runs/{id}/delegations` (zlecenia przebiegu) i `GET /api/runs/{id}/delegation` (jedno zlecenie z pełnym poleceniem, wynikiem i ścieżką od przebiegu głównego) dla czatu. Dostęp jak do przebiegu, polecenie, wynik i błąd zamaskowane (`delegation_view.py`).

## 0.30.1 — 2026-12-26
- `GET /runs/queue` zawęża do widocznych agentów przed limitami, więc nowsze cudze przebiegi nie wypierają własnych. Indeksy `agent_runs` (migracja `0122`).

## 0.30.0 — 2026-12-26
- `RunManager.can_use_tools`: czy przebieg agenta dostanie narzędzia (agent API bez narzędzi nie).

## 0.29.0 — 2026-12-26
- Usunięte numerowanie wyników i poprawka wyniku.

## 0.28.0 — 2026-12-26
- `RunManager.start(sourced=True)` dla kroku „Wynik z dowodem”: numerowane wyniki narzędzi (`ref` w zdarzeniu `tool_result`) i pełna treść wyniku w `run_events` do 512 KB zamiast skrótu. Maskowanie sekretów, uprawnienia i usuwanie bez zmian. Domyślnie wyłączone.

## 0.27.0 — 2026-12-26
- Pochodzenie danych agenta: `agent_runs.taint` i `taint_sources` (migracja `0112`), `provenance`, `RunManager.start(taint=)`. Etykieta przechodzi na wznowioną sesję i sub-agenta.
- `outside.py`: narzędzia wbudowane CLI i zewnętrzne serwery MCP zgłaszane obserwatorowi A46 ze strumienia zdarzeń.
- Bliźniak (A43): start agenta, krótkie zapytanie AI, osadzenia i Claude CLI odmawiają w przebiegu próbnym. Start agenta sprawdza też przebieg procesu w bazie, więc działa mimo zgubionego kontekstu.

## Niewydane
- Strumień na żywo wysyła też `element.changed` (rodzaj i identyfikator, bez treści) ze źródła wpiętego przez A45, tylko osobom z dostępem do elementu.
- Serwer MCP wymagający podpisu (`sigv4`) trafia do konfiguracji agenta jako przekaźnik XBPM, po wydaniu przepustki.
- Źródło zużycia AI `desktop`: rozmowa z agentem w aplikacji na pulpicie.
- Zużycie AI per wywołanie CLI (`usage.py`, tabela `ai_usage`, migracja `0099` z uzupełnieniem z `agent_runs` i `ai_calls`): źródło (chat, page, builder, process, agent, repair, assist), proces i przebieg procesu, agent, użytkownik, rozmowa, tokeny wejścia/wyjścia/pamięci podręcznej, koszt `total_cost_usd`, tury, czas wykonania. Wiersz przebiegu powstaje przy starcie (`start(source=...)`, delegacja dziedziczy po rodzicu), liczby dopisuje koniec przebiegu, krótkie zapytania (`complete`) zapisują liczby z wyniku CLI. Statystyki administratora (`usage_stats.py`, `usage_router.py`): `GET /api/usage/summary|groups|calls|models` (settings.manage).
- Lider pracy w tle co 5 s kończy uruchomienia agentów z wygasłą dzierżawą (`recover_loop`), nie tylko przy objęciu pracy. Wcześniej przebieg węzła, który zginął po wyborze lidera, wisiał jako „running” (próba trzech węzłów na PostgreSQL).
- Limity tokenów (`limits.py`, `limits_router.py`, tabela `token_limits`, kolumna `agent_runs.tokens`, migracja `0092`): limit dobowy lub miesięczny (UTC) per użytkownik, domyślny dla wszystkich, per wykonawca CLI i dla agentów systemowych (`repair`), wyłącznik `runtime.limits_enabled`. Start uruchomienia po przekroczeniu kończy się `429 limits.exceeded`, delegacje dziedziczą zgodę rodzica. API `/api/limits`, `/api/limits/me`.
- Wielowęzłowość (ADR-005): dzierżawy przebiegów (`owner_node`, `lease_until`, `cancel_requested`), przerwanie i podgląd z innego węzła przez bazę, globalny limit równoległości (migracja `0091`).
- Claude CLI dostaje `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` równe limitowi uruchomienia: narzędzie bez postępu (komenda lokalna, np. walidacja `sf` do 10 minut) nie jest już przerywane po 300 s.
- Katalogi wiedzy z `writable` nie dostają zakazu zapisu (`readonly_dirs`) i trafiają do `write_dirs`. Pozostałe katalogi wiedzy zostają tylko do odczytu.
- Nowy wykonawca `cursor-cli` (Cursor CLI): `cursor_cli.py`, reguły uprawnień w `.cursor/cli.json`, pamięć czatu do wznawiania rozmów, lista modeli z `--list-models`.
- API zgodne z OpenAI (pętla agenta, osadzenia, lista modeli) łączy się przez politykę ruchu wychodzącego (`HttpFactory.transport`): adres lokalny wolno, metadane chmury i link-local nie.
- Przed każdym przebiegiem CLI znikają z katalogu roboczego podłożone `CLAUDE.md`, `CLAUDE.local.md`, `.claude/` i `.github/hooks/` (`remove_planted`), a Claude CLI ma zakaz zapisu tych plików w `--settings`.
- Wiersz wyjścia CLI dłuższy niż 8 MiB jest pomijany bez trzymania w pamięci (`bounded_lines`), zapisane zdarzenie przebiegu ma najwyżej 64 KiB (długie napisy ucięte, `bounded_event`).
- Sprzątanie dysku (`app.run_retention`, co 6 godzin na węźle pracy w tle): katalogi przebiegów nieużywane od `run_retention_days` dni (domyślnie 0, czyli bez usuwania, rozmowy i trwające procesy zostają) oraz domy usuniętych agentów po dobie.
- Procesy zostawione w tle przez agenta giną z przebiegiem: Windows Job Object z `KILL_ON_JOB_CLOSE` (także po awarii API), inne systemy `killpg` po końcu (`runtime.jobs`).
- Działający sub-agenci jednego właściciela mają limit równy puli przebiegów (`runs.delegate_busy`), sprawdzanie limitów delegacji i start pod blokadą.

## 0.26.0 — 2026-12-25
- Limity tokenów obejmują krótkie zapytania: zużycie liczy się z `ai_usage` (jeden wiersz na przebieg albo zapytanie, bez odczytu z pamięci podręcznej), a `complete` po przekroczeniu zgłasza `LimitExceeded` (429 `limits.exceeded`) zamiast pytać model. Inne porażki nadal dają pusty tekst.
- Praca bez właściciela (np. agent systemowy źródeł) liczy się do limitu agentów systemowych.
- Usunięcie uruchomienia z historii nie odnawia limitu.
- `RunManager.ensure_can_ask`: sprawdzenie limitu przed zleceniem pracy w tle.

## 0.25.0 — 2026-12-24
- Hak `scope_providers` zawęża narzędzia uruchomienia przed wydaniem przepustki.

## 0.23.0 — 2026-12-17
- CLI i serwery MCP stdio dostają środowisko z listy dozwolonych (`app.core.child_env`): bez `ABPM_*` i obcych tokenów. Claude CLI z `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`.
- Nakładka npm `.cmd` jest zamieniana na `node <skrypt.js>` (`app.core.launcher`), inny skrypt wsadowy = błąd `runs.cli_launcher`. Prompt nigdy nie przechodzi przez cmd.exe.
- Prompt systemowy Claude z pliku (`--append-system-prompt-file`). Copilot: `--prompt=`, `--disallow-temp-dir`.
- Pliki z sekretami (konfiguracja MCP, prompt, zadanie OpenHands) znikają po pierwszym wierszu wyjścia CLI (`RunSpec.startup_files`). Przepustka MCP żyje tyle, co limit czasu przebiegu plus 10 minut. `recover()` unieważnia przepustki przerwanych przebiegów i kasuje ich pliki.
- Copilot CLI z własnym `COPILOT_HOME` (`<data_dir>/copilot`): konto z `config.json` użytkownika serwera, reszta (MCP, haki, wtyczki) usuwana przed każdym przebiegiem. Wcześniejsze rozmowy Copilota zaczynają nową sesję.
- Katalogi wiedzy tylko do odczytu (`RunSpec.readonly_dirs`): Claude przez `--settings` z regułą `Edit(//…/**)`, Copilot przez `--deny-tool=write(…/**)`. Zapis tylko w domu agenta.

## 0.22.1 (2026-12-14)
- Agent z serwerem MCP, który wymaga poświadczenia, startuje na SQLite. Konfiguracja serwerów zewnętrznych powstaje przed przepustką, więc audyt użycia poświadczenia nie czeka na blokadę zapisu.

## 0.22.0 — 2026-12-14
- `run_tool_providers`: narzędzia MCP zależne od uruchomienia.

## 0.21.0 (2026-12-13)
- Dostęp do przebiegów agentów (OWASP API1): lista, szczegóły, zdarzenia, strumień, przerwanie i usunięcie tylko dla właściciela przebiegu, właściciela przebiegu lub procesu, do którego należy praca agenta, i administratora (audytor tylko czyta). Cudzy przebieg = 404 (`visibility.py`).
- Katalogi wiedzy, które dotykają katalogu danych XBPM, nie trafiają do agenta jako `--add-dir` (także ze starszych źródeł).

## 0.20.0 — 2026-12-08
- Agenci i modele systemowe `openai-compatible` dostają wysiłek (`reasoning_effort`) i rozmiar kontekstu. Poziom wysiłku idzie bez zmian (Ollama zna nazwy z `/api/show`). Z rozmiarem kontekstu zapytania idą natywnym API Ollama (`/api/chat`, `num_ctx`), w OpenHands przez `ollama_chat`.

## 0.19.0 — 2026-12-08
- Ścieżki katalogów agenta, tylko dla administratora: `GET /api/agents/{id}/dirs` zwraca stały katalog agenta (`<data_dir>/agents/<id>`) i katalog roboczy jego ostatniego przebiegu (`<data_dir>/runs/…`, null gdy nie było uruchomień). Cudzy/nieznany agent = 404, brak uprawnień = 403. Testy w `test_agent_dirs.py`.

## 0.18.0 — 2026-12-02
- Dziennik zadań AI: przebieg ma `kind` (agent, process, chat, repair, delegation) i `context_ref` (przebieg procesu). Krótkie wywołania AI (`complete`) zostawiają wiersz w `ai_calls` (rodzaj, wykonawca, model, wynik, czas). `GET /runs/activity` łączy oba źródła z filtrami `kind`, `status`, `runtime` i stronicowaniem. `GET /runs/queue` zwraca też `kind`, `runtime`, `context_ref`. Migracja 0058.

## 0.17.1 — 2026-12-02
- `RunManager.complete_tracked`: jednorazowe zapytanie do AI widoczne na zatoce pod podaną nazwą. `GET /runs/queue` zwraca też `done` (50 ostatnio zakończonych).

## 0.17.0 — 2026-12-02
- Stały katalog agenta `<data_dir>/agents/<id agenta>/` (`wiedza/`, `skrypty/`, `INDEKS.md`, moduł `agent_home`): przeżywa kolejne uruchomienia, dostaje go agent z narzędziami plikowymi lub poleceniami (Claude CLI i Copilot CLI przez `--add-dir`) wraz z opisem w prompcie. Katalog przebiegu bez zmian. Testy w `test_runs.py`.

## 0.16.0 — 2026-12-01
- `RunManager.assist_choice(s, purpose)`: wykonawca i model krótkich zapytań z Ustawień (pusty model = domyślny wykonawcy, alias Claude u innego wykonawcy też). `complete()` nie przełącza się już po cichu na API OpenAI, gdy brak Claude CLI: używa zawsze wykonawcy z Ustawień.

## 0.15.0 — 2026-12-01
- `complete(..., purpose="process")`: model z `processes.system_agent_id`, a bez niego z `runtime.assist_agent_id`. Domyślne `purpose="assist"` działa jak dotąd.

## 0.14.1 — 2026-11-28
- `openai-compatible`: niedostępny serwer narzędzi MCP (np. zły `ABPM_INTERNAL_API_URL`) nie znika już po cichu. Przebieg dostaje wpis „Serwer narzędzi „abpm” nie odpowiada…” z podpowiedzią, agent pracuje dalej bez tych narzędzi (test).
- Polityka ruchu wychodzącego (`app/core/outbound.py`): dozwolony loopback działa też po IPv6 (`::1` ma w Pythonie flagę `is_reserved` i był odrzucany, a Windows rozwiązuje `localhost` najpierw na `::1`). Test `tests/test_outbound.py`.

## 0.14.0 — 2026-11-28
- `RunManager.embedding_model`: bieżący model osadzeń (pusty bez modelu albo adresu), dla indeksu „Dane z XBPM”.
- `RunManager.embed`: `/embeddings` serwera API zgodnego z OpenAI (adres i poświadczenie jak dla agentów, model z Ustawień), kolejność wg `index`.

## 0.13.0 — 2026-11-28
- `assist_text`: asystent pola tekstowego przez `complete()` (domyślny model z Ustawień), prompt z poleceniem, obecnym tekstem i formatem (Markdown edytora albo czysty tekst), odpowiedź bez otaczającego bloku kodu. Widoczny na zatoce jako przebieg wirtualnego agenta `assistant` („Asystent tekstu”, `LiveHub.track_ephemeral`, uzgadnianie z bazą go nie usuwa).

## 0.12.0 — 2026-11-26
- Agent `openai-compatible` działa przez OpenHands SDK (`runtime/openhands.py`, proces roboczy `backend/openhands_worker`): serwer modelu daje tylko adres API, a pliki, powłoka, wiedza i MCP (HTTP i stdio) idą przez OpenHands. Plik zadania z kluczem i przepustką w `run-secrets`, usuwany po przebiegu. Rozmowy w `<data_dir>/sessions/openhands`. Brak venv = błąd `runs.openhands_not_ready` z poleceniem instalacji.
- Lekka pętla `/chat/completions` (`openai_compat.py`) zostaje tylko dla `complete()`.
- Możliwości jak w CLI: grupy „odczyt plików” → `file_editor` (podgląd), `glob`, `grep`, „zapis plików” → zapis przez `file_editor`, „powłoka” → `terminal` (PowerShell na Windows). Narzędzia plikowe idą przez straż ścieżek (`openhands_worker/guard.py`): zapis tylko w katalogu roboczym, odczyt także w katalogach wiedzy, odmowa jako wynik narzędzia z błędem. Narzędzia MCP spoza listy agenta nie trafiają do modelu (`filter_tools_regex`). Katalogi wiedzy w prompcie systemowym. Grupa „web” nie ma odpowiednika w OpenHands. Koszt i tokeny liczone dla przebiegu, nie dla całej rozmowy.

## 0.11.1 — 2026-11-26
- Strumień na żywo: dziennik (poziom DEBUG) podaje liczbę strumieni użytkownika przy każdym otwarciu i zamknięciu. Test potwierdza, że rozłączenie klienta zwalnia subskrypcję od razu, a nie przy następnym pingu.


## 0.11.0 — 2026-11-26
- Strumień na żywo bez trwałej odmowy 429: limit 12 strumieni na użytkownika, a przy przekroczeniu najstarszy dostaje ramkę `replaced` (nowa karta zawsze się łączy). Subskrypcja powstaje przy pierwszej ramce odpowiedzi, więc zerwanie przed startem jej nie zostawia. Usunięte `can_subscribe` i `too_many_streams`.
- `/api/internal/demote` zamyka strumienie ramką `bye`: klienci przechodzą na nowy węzeł od razu, a wygaszanie starego nie czeka na otwarte karty (wcześniej do 30 min).

## 0.10.0 — 2026-11-26
- Strumień na żywo: przy pustej sali uzgadnianie z bazą co 30 s (`IDLE_RECONCILE_S`), nowy przebieg na węźle przywraca rytm 2 s. Nasłuch nie woła modelu.

## 0.9.0 — 2026-11-25
- Odpowiedzi narzędzi w zdarzeniach `tool_result` do 100 000 znaków (było 4000), bo obcięty JSON nie dawał się czytać po ścieżce.

## 0.9.0 - 2026-11-25
- Delegacja do sub-agentów ([ADR-004](../../../docs/adr/ADR-004-delegacja-do-sub-agentow.md)): migracja `0042` (`agent_runs.parent_run_id`, `depth`, `delegation_task`), `RunManager.start(parent_run_id, delegation_task)`, dziecko omija kolejkę, kaskadowe przerwanie, `RunManager.emit`, `delegation.py` (narzędzia `delegate_to_agent`, `list_sub_agents`, sekcja promptu rodzica), ustawienia `runtime.max_delegation_depth` i `runtime.max_delegations_per_run`. `GET /runs/{id}` zwraca `sub_agents` (suma kosztu i tur poddrzewa), `GET /runs` pomija dzieci (`include_children`). Claude CLI dostaje `MCP_TOOL_TIMEOUT`.

## 0.8.0 - 2026-11-25
- `GET /api/runs/queue`: trwające i czekające zadania agentów (FIFO, pozycja, czas oczekiwania), limit puli; cudzy prywatny agent pominięty.

## 0.7.0 — 2026-11-24
- `GET /api/agents/{id}/activity`: uruchomienia w toku i w kolejce, z ostatniej godziny i doby, średni czas, limit współbieżności (dostęp jak do agenta).

## 0.6.0 — 2026-11-24
- Wykonawca `copilot-cli` (`copilot_cli.py`): `copilot -p` + strumień JSONL, rozmowa przez `--session-id`, grupy narzędzi spoza wyboru agenta odrzucane `--deny-tool`, MCP z pliku XBPM (`--additional-mcp-config`). `ClaudeCliRuntime` ma punkty rozszerzenia (`argv`, `parser`, `stdin_text`, `LineParser.final`).
- Katalog modeli (`catalog.py`): `GET /api/models?runtime=&q=&limit=&offset=&refresh=` — Claude (aliasy), Copilot (z CLI), API OpenAI (`GET {adres}/models` z poświadczeniem); pamięć podręczna 5 min, brak listy = `problem` zamiast błędu.

## 0.5.0 — 2026-11-24
- `metrics`: jeden kontrakt metryk (czas, oczekiwanie, tury, tokeny, cache, koszt, narzędzia); brak pomiaru = `null`. `GET /runs/metrics?agent_id=` — agregacja per agent.

## 0.2.0 — 2026-11-24
- Zdarzenie `thinking` (myślenie agenta) w strumieniu; `RunManager.complete` — jednorazowe krótkie zapytanie do AI.

## 0.1.1 — 2026-11-23
- `RunManager.builtin_providers`: wbudowane narzędzia MCP XBPM dla agenta (np. pamięć A12) trafiają do przepustki, `--allowedTools` i promptu; serwer MCP XBPM startuje także bez narzędzi usług.

## 0.2.0 — 2026-11-23
- Uruchomienie dostaje także serwery MCP przypięte do wybranych skilli agenta.

## 0.1.0 — 2026-11-23
- Claude CLI `-p --output-format stream-json`: izolacja `--restricted`, `--tools`, `--strict-mcp-config`, `--permission-prompts none`; bez pomijania zgód.
- Przepustka MCP per uruchomienie, konfiguracja MCP w pliku poza katalogiem roboczym (usuwana), audyt każdego wywołania narzędzia.
- Limit równoległości i czasu z Ustawień, przerwanie (całe drzewo procesów), SSE z deltami tekstu, odzyskiwanie po restarcie.
- Parser testowany na nagranych strumieniach prawdziwego CLI 2.1.330.

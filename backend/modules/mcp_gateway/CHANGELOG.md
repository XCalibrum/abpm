# CHANGELOG — A08 mcp_gateway

## 0.18.0 (2026-12-31)
- Zmiana serwera MCP przyjmuje `env_keep`: nazwy zapisanych zmiennych, które zostają obok nowych z `env`.

## 0.17.0 (2026-12-31)
- Narzędzia operacji usługi także osobno na każde aktywne środowisko (`ToolRef.environment`).

## 0.16.0 (2026-12-30)
- `BuiltinTool.destructive` i `describe`, `DECIDED_GRANT`. Brama przekazuje barierze wywołania usuwające (także operacje DELETE usług).

## 0.15.0
- Transport `addon`: serwer obsługiwany przez dodatek (`save_addon_server`). Nie da się go utworzyć ani zmienić przez API, CLI go nie uruchamia, eksport `mcpServers` go pomija. `BuiltinTool.granted`.

## 0.14.0
- Wywołanie i wykrywanie narzędzi respektuje `gateway.mcp_blocked` (serwer wyłączonego dodatku).

## 0.13.0 — 2026-12-27
- Bariera A46 w bramce: odmowa przed wywołaniem i wstrzymanie wyniku, którego agent z narzędziami omijającymi bramkę nie może dostać.

## 0.12.0 — 2026-12-27
- `RESULT_KEEPERS`: pełna odpowiedź usługi (ponad 20 tys. znaków) trafia do odbiorców przed obcięciem dla agenta.

## 0.11.0 — 2026-12-26
- Usunięte numery wyników narzędzi.

## 0.10.0 — 2026-12-26
- Operacja z poczekalnią zwraca agentowi `status: held` z numerem zamiast wyniku, a jej opis o tym uprzedza (A41).
- Numery wyników narzędzi (`t1`, `t2`…) dla kroku „Wynik z dowodem” (A40): `issue(number_from=)`, `split_number`, `last_number`, kolumna `mcp_grants.result_no` (migracja `0118`). Numer jest osobnym blokiem treści. Bez `number_from` odpowiedzi są takie jak dotąd.

## 0.9.0 — 2026-12-25
- Narzędzie operacji z czasem ważności odczytu ma argument `fresh` (wymusza źródło), a wynik ze śladu pole `trace` (A44). `ToolInfo.fresh_arg`.
- `observe.py`: `tools/call` zgłasza argumenty i pochodzenie wyniku obserwatorowi A46. Jego błąd nie zmienia wyniku narzędzia.
- Bliźniak (A43): wywołanie narzędzia, zewnętrzny serwer MCP i przekaźnik w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.

## 0.8.0 — 2026-12-23
- Serwery MCP HTTP z poświadczeniem `sigv4`: XBPM podpisuje wykrywanie i wywołania narzędzi, agenci CLI dostają przekaźnik `POST/DELETE /api/mcp/relay` (`relay.py`) zamiast adresu i kluczy. `needs_relay`.

## Niewydane
- Katalog z portalu: wersje o 1 do 3 członach (rejestr zapisuje „1.0”) są normalizowane do `x.y.z`, a błędna pozycja jest pomijana zamiast odrzucać cały katalog. Data weryfikacji (`package_data.VERIFIED`) tylko dla 7 serwerów uruchomionych na prawdziwym npx: Slack, Airtable, Notion, Supabase, HubSpot, Todoist, GitLab.
- Paczki z portalu: pojedynczy plik `abpm.<rodzaj>/N` (np. `abpm.mcp/1`, tylko takie przyjmuje rejestr) jest zawijany w `abpm.package/1`, więc pobranie z portalu zawsze idzie przez import ze Współdzielenia (`portal.wrap`).
- `agent_package_plan` i pole `ready_to_install` w widoku paczki agenta.
- `GET /api/mcp/portal` i `GET /api/mcp/portal/{slug}/pack` (surowy plik paczki do importu we Współdzieleniu) dla każdego zalogowanego, podgląd i instalacja paczki MCP zostają pod `mcp.manage`.
- Katalog gotowych paczek z portalu Calibrum (`portal.py`, format `abpm.portal-catalog/1`): `GET /api/mcp/portal` (q, rodzaj, litera, język, strony, `refresh` ręcznie), `POST /api/mcp/portal/{slug}/preview` i `/install` (paczki MCP przez zwykły import `abpm.mcp-package/1`). Bufor w `<data_dir>/portal-catalog.json` (15 minut), błąd portalu zostawia ostatnią kopię, bez internetu zostaje bufor, paczka z `min_version` nowszym niż XBPM jest oznaczona jako niewspierana i nie da się jej pobrać. Rodzaje paczek jak w portalu (package, agent, process, mcp, skill, knowledge, service, page, object, guide, bundle). Paczka MCP z portalu musi być w formacie `abpm.mcp-package/1`, inne formaty instaluje się we Współdzieleniu. Katalog przyjmuje tylko adresy https, odrzuca nieznane pola i teksty podobne do sekretów.
- Katalog pakietów MCP (`todo/mcp.md`, faza 1): 100 popularnych aplikacji (`package_data.py`), dokument `abpm.mcp-package/1` i katalog `abpm.mcp-catalog/1`, tabela `mcp_packages` (importowane pakiety), kolumny `package_slug` i `package_version` na serwerze MCP (migracja `0101`). API: `GET /api/mcp/packages` (q, litera, grupa, dostawca, rodzaj poświadczenia, gotowość, zainstalowane, sortowanie, strony), szczegóły z przewodnikiem, `install` (serwer zostaje tylko po udanym wykryciu narzędzi, stdio wymaga `confirm_commands`), `uninstall`, eksport pakietu i katalogu, podgląd i import (kolizja: pomiń albo zmień nazwę, adres HTTP przez `OutboundPolicy.precheck`, odrzucanie sekretów i nieznanych pól, walidacja ikony), `GET /api/mcp/agent-packages` (Agent Google, tylko odczyt). Gotowość `ready` mają tylko pakiety ze znanym serwerem MCP, reszta ma `catalog` i instalacja jest zablokowana.
- `RichResult(value, images)`: narzędzie wbudowane może zwrócić obok tekstu obrazy (treść MCP `image`), np. zdjęcie z bazy wiedzy.
- Serwer MCP HTTP pod adresem lokalnym (localhost, 127.0.0.1, ::1) dodaje i zmienia tylko administrator (`server.execute`), połączenie z pętlą zwrotną tylko dla takiego adresu (`is_local_url`).
- Klucz w parametrze adresu serwera HTTP jest maskowany w API, eksporcie i audycie (`mask_url`), zapis zamaskowanego adresu zostawia zapisany klucz.
- Poświadczenie serwera HTTP podpina tylko jego właściciel, także po zmianie adresu.
- Serwer stdio dodaje i zmienia (transport, polecenie, argumenty, zmienne) tylko osoba z `server.execute`, także przy imporcie. `mcp.manage` wystarcza do serwerów HTTP.

## 0.5.0 (2026-12-07)
- `call_tool(server, name, arguments, gateway)`: XBPM sam wywołuje narzędzie zewnętrznego serwera (HTTP i stdio). `McpClientError` w publicznym API.

## 0.4.0 — 2026-11-26
- Import i eksport serwerów w formacie `mcpServers` (Claude Desktop, Claude Code, Cursor, VS Code `servers`, pojedynczy serwer). `interchange.parse/render`, `importer.preview/apply/export`.
- `POST /api/mcp/servers/import/preview` (bez zapisu i uruchamiania), `POST /api/mcp/servers/import` (kolizje: pomiń, zastąp bez zmiany id, dodaj z sufiksem, stdio tylko z `confirm_commands`, jawny token z nagłówka trafia do nowego poświadczenia `bearer`), `GET /api/mcp/servers/export?ids=` (wartości `env` i nagłówki jako `${NAZWA}`). Audyt `mcp.import`, `mcp.export`.
- `export_spec`/`import_spec` dla `abpm.mcp/1` (A24), `OutboundPolicy.precheck` (adres bez DNS) w core.

## 0.3.0 — 2026-11-23
- `Grant.user_id` / `issue(user_id=…)` (migracja `0030`): przepustka niesie inicjatora przebiegu; narzędzia zapisu Budowniczego (A21) działają z jego uprawnieniami. Stare przepustki: `None`.

## 0.2.0 — 2026-11-23
- `PUT /api/mcp/servers/{id}` — zmiana serwera (nazwa, polecenie/adres, poświadczenie; `env` pominięte = bez zmian) i od razu ponowne wczytanie narzędzi.

## 0.1.0 — 2026-11-22
- Serwer MCP XBPM (`POST /api/mcp`) z przepustkami uruchomień: agent widzi i woła tylko narzędzia z przepustki.
- Narzędzia = włączone operacje usług (A07); nazwy ASCII `usluga__operacja`, odwołania po (usługa, operacja).
- Rejestr zewnętrznych serwerów MCP (stdio/HTTP) z wykrywaniem narzędzi; zmienne środowiskowe szyfrowane.
- `client_config` — wpis do `claude --mcp-config`; rejestr narzędzi wbudowanych (`BuiltinTool`).

# A08 — mcp_gateway (brama MCP)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.10.0 · **Źródło:** adaptacja — xbpm `modules/mcp` (`server.py`: `handle`,
`_error`, kody JSON-RPC, limity, maskowanie; `client.py`: `rpc`, `discover_tools`, `parse_tools`).
Nowe: przepustki uruchomień, transport stdio, narzędzia generowane z usług.

## (a) Cel
XBPM jako serwer MCP dla agentów (ADR-001 D6): każda usługa automatycznie publikuje narzędzia;
rejestr zewnętrznych serwerów MCP, które agent może dostać obok narzędzi XBPM.

## (b) Kontrakt
**provides:** zob. `manifest.json` — przepustki (`issue/verify/revoke_run`), katalog (`list_tools`,
`tools_for`, `ToolRef`, `ToolInfo`), `BuiltinTool`, `client_config`, `credential_usage`, API.
**requires:** A03, A04, A06, A07, core · **api_requires:** A03

## (c) Jak działa
1. A09 przy starcie uruchomienia wydaje przepustkę (`issue`) z narzędziami agenta i wkłada token
   do `--mcp-config` (`Authorization: Bearer`); w bazie tylko SHA-256 tokenu; wygasa (4 h) i jest
   unieważniana po uruchomieniu (`revoke_run`).
2. `tools/list` = narzędzia z przepustki (usługi + wbudowane); `tools/call` → `ServiceGateway.call`
   z aktorem `agent` i `run_id` (audyt), sekret dokłada XBPM — agent go nie zna. Operacja z `fresh_seconds` ma dodatkowy argument `fresh`
   i idzie przez `ServiceGateway.read`, a wynik ze śladu (A44) ma pole `trace` ze znacznikiem czasu.
3. Błąd usługi wraca do agenta jako `isError: true` z komunikatem ludzkim (agent może poprawić argumenty).
4. Nazwa narzędzia: `slug(usługa)__operacja` (ASCII, ≤ 64), unikalny przedrostek przy kolizji.
5. Zewnętrzne serwery: stdio (polecenie na serwerze XBPM, env szyfrowane per klucz) albo HTTP
   (poświadczenie → nagłówek); wykrycie narzędzi przy zapisie i na żądanie, błąd zapisany w `last_error`.
6. Import i eksport (`interchange.py`, `importer.py`): plik `mcpServers` (także `servers` z VS Code i pojedynczy
   serwer). Podgląd niczego nie zapisuje ani nie uruchamia. Import stdio wymaga `confirm_commands`, jawny token
   z nagłówka trafia do nowego poświadczenia `bearer`, placeholder `${NAZWA}` w env zostawia wartość do uzupełnienia,
   a w nagłówku wskazuje poświadczenie o tej nazwie (`placeholder_name`). Eksport nie zawiera wartości env ani tokenów.
   Adres HTTP przechodzi `OutboundPolicy.precheck` (bez DNS), pełna kontrola SSRF zachodzi przy połączeniu.
7. Katalog pakietów (`packages.py`, `package_data.py`): 100 popularnych aplikacji, każda z ikoną znakową, przewodnikiem poświadczeń
   (`name`, `summary`, `steps`, `credential_fields`, `oauth`, `provider_setup`, `verification`, `common_errors`), wersją i źródłem.
   Gotowość `ready` tylko tam, gdzie znany jest serwer MCP (`TRANSPORTS`), reszta `catalog` i instalacja zwraca 409. Instalacja
   tworzy zwykły serwer MCP (`package_slug`), zapisuje go przed wykryciem (osobna sesja do odczytu poświadczenia) i przy błędzie
   wykrycia usuwa, a w audycie zostaje `mcp_package.install` z `failure`. Import przyjmuje tylko konfigurację: nieznane pola,
   teksty podobne do kluczy i tokenów oraz zła ikona (PNG, WebP, JPEG do 64 KB, sprawdzany nagłówek) dają 422.
   Paczki agentów (`AGENT_PACKAGES`, Agent Google) są na razie tylko do odczytu: instalacja agenta to osobna faza.

8. `observe.py`: przed `tools/call` zgłasza argumenty, po nim pochodzenie wyniku (port `services.ToolWatch`, A46).
   Błąd obserwatora zostaje w logu, wynik narzędzia się nie zmienia.

## (d) Granice — czego moduł NIE robi
- Nie uruchamia agentów (A09) i nie decyduje o narzędziach agenta (A10).
- Bez strumienia SSE od serwera (`GET /api/mcp` → 405); bez wywoływania narzędzi zewnętrznych
  serwerów przez XBPM — Claude CLI łączy się z nimi bezpośrednio.

## (e) Kryteria akceptacji i testy
- [x] przepustka: brak/zła/wygasła/unieważniona → 401; negocjacja wersji; powiadomienia → 202
- [x] agent widzi i woła tylko narzędzia z przepustki; audyt z aktorem agent i run_id
- [x] wbudowane narzędzia tylko z przepustką
- [x] wykrywanie HTTP (sesja, SSE) i stdio (prawdziwy proces, env przekazane, nie zwracane)
- [x] poświadczenie → nagłówek `client_config`; blokada usunięcia poświadczenia
- [x] import `mcpServers`: warianty wejścia, podgląd bez zapisu, stdio dopiero po zatwierdzeniu, kolizje, SSRF,
      eksport bez sekretów, round trip eksport → import (`tests/test_interchange.py`)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/mcp_gateway`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.7; ADR-001 D4, D6

## Numery wyników
Przepustka z `number_from` (tylko krok „Wynik z dowodem”) dokłada przed wynikiem blok `[t3]`. Licznik `result_no` leży w bazie, więc numery są stałe mimo równoległych wywołań i kolejnej tury. Numer jest przydzielany i zapisany przed wywołaniem narzędzia. A09 zdejmuje blok przed zapisem zdarzenia (`split_number`), więc dane narzędzia w procesie zostają bez zmian. Zewnętrzne serwery MCP i narzędzia wbudowane CLI nie przechodzą przez bramkę i numeru nie mają.

## Podpis SigV4

Serwer HTTP z poświadczeniem rodzaju `sigv4` (A06) nie ma stałych nagłówków: każde żądanie jest podpisywane (`services/sigv4.py`). Włącza to wyłącznie rodzaj poświadczenia, pozostałe serwery działają jak dotąd.

- Wykrywanie narzędzi i `call_tool`: XBPM podpisuje sam (`ServiceGateway.http_auth`).
- Agenci CLI (`relay.py`): wpis w `--mcp-config` wskazuje `/api/mcp/relay` z przepustką uruchomienia i zaszyfrowanym zakresem (serwer, narzędzia, skrót przepustki). Klucze nie opuszczają XBPM. Przy zawężonych narzędziach przekaźnik przepuszcza tylko `initialize`, `ping`, `notifications/*`, `tools/list` i dozwolone `tools/call`. Wywołania narzędzi: audyt `mcp_server.relay_call`.
- Bez strumienia GET od serwera (405), jak w endpoincie `/api/mcp`.

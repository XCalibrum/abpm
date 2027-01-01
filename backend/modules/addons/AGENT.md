# A42 — addons (dodatki)

Ogólny host dodatków. Dodatek to osobne repozytorium (np. `XCalibrum/xbpm-udm`, Apache 2.0) wydawane jako ZIP.

- Układ ZIP: `addon.json`, `python/<pakiet>/` (z funkcją `create(host) -> APIRouter`), `web/index.js` (ES module),
  opcjonalnie `requirements.txt` (instalowane do `<dodatek>/site`, nie do środowiska aplikacji, a skompilowane do `addons/.sites/<id>/<nazwa>` z nazwą w `<dodatek>/site.txt`).
- `"layer": true` w `addon.json`: interfejs eksportuje `Layer`, pokazywany na każdym ekranie (XBPM Voice).
- Zdarzenia z dodatku: `router.trigger_stream(source)` to asynchroniczny generator, który oddaje `None`, gdy źródło jest
  gotowe, potem ładunki (dict). Usługę wyzwalającą (`kind = addon`, A19) zakłada `Host.save_trigger`, a `"triggers":
  {"pl": "Urządzenie"}` w `addon.json` pokazuje źródło na ekranie nowej usługi. Aktualizacja dodatku uruchamia słuchaczy od nowa.
  `Host.trigger_runs(s, usługa, _dedupe)` oddaje przebiegi uruchomione przez to zdarzenie.
- Własne elementy dodatku do udostępniania: `router.share_kinds = {"<nazwa>": {"label", "get", "set_visibility"}}`,
  `get(id)` oddaje `{owner_id, name, visibility}` albo `None`. W UI `ShareButton kind="x.<id>.<nazwa>"`.
- Narzędzia dla agentów: `router.agent_tools = {"scopes": [...], "tools": [...]}`, pola opisuje
  `modules/builder/addon_tools.py`. Dodatek nie sprawdza sam tożsamości ani rozmowy przewodnika, ale reguły swoich
  danych i `call.foreign` (obce dane w przebiegu) sprawdza sam.
- `start_process` i `call_mcp_tool` działają jako zalogowana osoba i przyjmują tylko dane od człowieka. Bariera na obce
  dane (A46) i dziennik skutków (A41) należą do przebiegów: proces je ma, samo wywołanie narzędzia z dodatku nie, zostaje
  w audycie.
- Serwery MCP obsługiwane wewnątrz XBPM: `router.mcp_servers` (kontrakt w `agent_servers.py`). Dodatek zakłada wpis `Host.save_agent_server` (wymaga `mcp.manage`), po zmianie elementu woła `refresh_agent_server`. Stronę elementu daje pod `/addons/<id>/<item_id>`. Narzędzia dostają prawa osoby, która uruchomiła agenta, bez niej nie działają.
- Nowa wersja: `GET /api/addons/updates` czyta numer z przekierowania `releases/latest` (znacznik wydania `vX.Y.Z` musi odpowiadać `version` w `addon.json`). Tylko dodatki z `CATALOG`.
- Wyłączenie (`POST /api/addons/{id}/disable`) niczego nie usuwa: znacznik `addons/.disabled-<id>` zatrzymuje trasy,
  interfejs, narzędzia agentów, słuchaczy wyzwalaczy i serwery MCP, których argumenty wskazują katalog dodatku.
- Pliki: `Host.read_file(s, actor, odnośnik, run_id)` (id, `{"$file": …}` albo `attachments/…` przebiegu, z prawami osoby) i `Host.save_file`. Dodatek z samymi narzędziami ustawia `router.agent_server = "Nazwa"`, a XBPM przy instalacji zakłada jeden wspólny serwer MCP.
- Komendy lokalne: `router.local_commands = [definicja jak w A33]` (`id` bez przedrostka dodatku, ścieżki skryptów pełne, z katalogu dodatku). XBPM zakłada brakujące przy instalacji (istniejących nie zmienia), wyłącza razem z dodatkiem i usuwa przy odinstalowaniu.
- Dane dodatku: `<data_dir>/addons-data/<id>` (przetrwają aktualizację i usunięcie).
- Poczta: `Host.send_mail` i `mail_login` idą tym samym zabezpieczonym transportem co poczta systemowa (A28). Treść spoza firmy, którą narzędzie oddaje agentowi, dodatek zgłasza `Host.mark_foreign`, a przed własną drogą na zewnątrz woła `Host.ensure_real`.
- Zdarzenia z dodatku mogą nieść `_dedupe` (stały klucz wiadomości u źródła), a `{"_waiting": "powód"}` pokazuje, na co słuchacz czeka.
- Publiczna strona dodatku (bez logowania): `"public": true` w `addon.json`, trasy w `router.public_api` (od `/{token}`, pod `/api/public-x/<id>`), interfejs w `web/public.js` z funkcją `mount(element, {api, token, locale})` (może zwrócić funkcję sprzątającą). Adres dla gościa: `/public/x/<id>/<token>`. Token losowy, co najmniej 16 znaków `A-Za-z0-9_-`, dodatek sprawdza go sam i na zły odpowiada 404. Trasy publiczne nie używają `current_user`. Strona działa na tym samym adresie co XBPM: treści od gościa i z modelu nigdy przez `innerHTML`. Przez most tylko, gdy `await router.public_external(token)` oddaje `True`. Dźwięk odtwarzaj przez Web Audio.
- `Host.start_guest_process` uruchamia proces z danymi gościa (etykieta spoza firmy, tylko proste rodzaje pól, limit na godzinę, audyt). `api_credentials`, `check_api_credential` (przy zapisie) i `api_key` dają klucz API z sejfu.
- Goście z kodem (moduł `guests`, A52): `router.guest_subjects = async (s, item_id) -> {owner_id, name, path, external} | None`, ekran właściciela to `panels.Guests` (`kind="x.<id>"`, `subjectId`), na stronie publicznej `Host.guest_can_request`, `guest_request_code`, `guest_login`, `guest_visitor` (kim jest gość, sprawdzane przy każdym żądaniu, sesja w nagłówku `X-XBPM-Guest`), `guest_logout`, a przy usuwaniu elementu `guest_forget`. Nazwa dodatku do 14 znaków. `Host.seal` i `unseal` dla wartości, które dodatek musi odczytać.
- Klocki stron (tylko z `"public": true`): `router.page_blocks = {"<klocek>": {label: {pl, en}, hint: {pl, en}, choices, allowed, open}}`: `choices(s, actor, q=, ids=, limit=, offset=) -> {items: [{id, name}], total}`, `allowed(s, actor, id) -> bool`, `open(s, id) -> token | None`. Klocek rysuje `web/public.js`: `mount` dostaje też `embedded: true` i stałe `session`. `Host.pages_with(s, klocek, id)`: na jakich stronach stoi element.
- Łączniki usług: `router.connectors() -> {"<rodzaj>": łącznik}`. System pojawia się przy dodawaniu usługi zewnętrznej, a jego operacje działają jako narzędzia MCP i w kroku „Wywołaj usługę”. Kontrakt łącznika: `modules/services/connectors.py`. Łącznik nie przechowuje haseł, dostaje je z sejfu w `conn.credential`.
- Interfejs obiektu zewnętrznego: `router.object_interface`. Zwykła usługa (REST, SOAP) z operacjami przypisanymi do metod staje się źródłem obiektów. Kontrakt: `modules/services/interfaces.py`.
- Teksty w innych językach (jak w formularzach): w UI `translateRef="x.<id>:<element>:<pole>"` i `translateFrom` (język oryginału) w `InputField` i `TextArea` albo `ui.FieldTranslations`, a `router.field_owners = async (s, element) -> owner_id | None` mówi, kto może je czytać i zapisywać (właściciel albo administrator). Po stronie serwera `Host.field_values(element, locale)` i `Host.forget_field_values(s, element, pole)` przy usuwaniu.
- Odsłuch tekstów platformy: `router.read_aloud` z `async available(język) -> bool` i `async say(tekst, język) -> WAV`. `available` daje `False`, gdy serwer mowy nie odpowiada, wtedy ikony nie ma. Używają go kroki „Prezentuj” przewodników (`modules/guides`), które przekazują tylko zapisany tekst kroku.
- `Host.ask_ai(..., effort="none")` wyłącza myślenie modelu w API zgodnym z OpenAI.
- Dodatek korzysta tylko z `Host` (`host.py`). Zmiana niezgodna = wyższe `API_VERSION`.
- Instalacja to uruchomienie obcego kodu na serwerze, więc wymaga `server.execute` i jest audytowana.
- UI: `frontend/src/modules/addons`. Testy: `pytest modules/addons`.

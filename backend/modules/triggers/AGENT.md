# A19 — triggers (usługi wyzwalające i harmonogram)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.10.0 · **Źródło:** nowy (webhook wzorowany na xbpm „web-to-process”).

## (a) Cel
Uruchamianie procesów bez człowieka: zdarzenie z zewnątrz (webhook, SOAP, Kafka, RabbitMQ) albo z harmonogramu (cron).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A14 (procesy), A15 (silnik).

## (c) Jak działa
1. `TriggerService` publikuje zdarzenie o nazwie `event_name`; startują procesy z bloczkiem „Zdarzenie” o tej nazwie.
   Pola ładunku o kluczach zgodnych z parametrami wejściowymi procesu wypełniają je; reszta idzie do agentów jako tekst.
2. **Odporność:** zdarzenie jest najpierw zapisane (`TriggerEvent`, idempotencja po `(usługa, dedupe_key)` — nagłówek
   `Idempotency-Key`/`X-Event-Id` albo `temat:partycja:offset` z Kafki), potem przetwarzane; pętla ponawia czekające
   (backoff, najwyżej 5 prób) i nie startuje drugi raz procesu, który już wystartował (`TriggerEvent.runs`).
   Offset Kafki jest potwierdzany dopiero po zapisie zdarzenia.
3. **Harmonogram** (`kind = schedule`): zwykła usługa z `event_name`, `config = {cron}`. Procesy czekają na jej zdarzenie
   bloczkiem „Zdarzenie” jak na każde inne. `ScheduleState(service_id, next_at)` w bazie, termin przejmuje się atomowo
   (`UPDATE … WHERE next_at = poprzedni`), więc dwa węzły nie uruchomią go podwójnie, zaległość po przestoju wykonuje się
   raz. Uruchomienie = `TriggerEvent` (ładunek `{harmonogram, uruchomiono}`, źródło `schedule:<termin>` albo `now:<id>`
   z „Uruchom teraz”). Strefa: `ABPM_SCHEDULE_TIMEZONE`. Migracje `0054`, `0060`, `0063`, `0064`.
4. Webhook: token w adresie, w bazie tylko skrót; token widać raz (utworzenie/rotacja); nieznany/wyłączony token → 404.
5. Autoryzacja webhooka (`config.auth.mode`): `token` (domyślny) albo `oauth_external` albo `oauth_internal` — dodatkowo wymagany `Authorization: Bearer <JWT>`
   z IdP (`oauth.py`: tylko algorytmy asymetryczne, klucz z JWKS po `kid`, odświeżanie przy nieznanym `kid`, pobieranie przez politykę SSRF).
   Odrzucenie = 401 bez powodu w odpowiedzi (powód w logu).
   Tryb `oauth_internal`: XBPM sam wydaje tokeny (`oauth_server.py`): klient (`OAuthClient`, sekret jako SHA-256) pobiera JWT ES256
   z `POST /api/oauth/token` (client credentials), `aud` = id usługi, ważny 1 h; klucze podpisujące `OAuthKey` (prywatny zaszyfrowany)
   i `GET /api/oauth/jwks`. Rotacja klucza nie unieważnia wydanych tokenów, usunięcie klienta unieważnia jego tokeny od razu.
   Adres webhooka zostaje stały, a sekretem jest token dostępu.
6. Kafka i RabbitMQ: adres serwera, TLS i CA w usłudze. Uwierzytelnienie z poświadczenia ogólnego A06 (`config.credential_id`, opcjonalne): `basic` (Kafka SASL PLAIN/SCRAM wg `sasl_mechanism`), `bearer` albo `oauth2_client_credentials` (Kafka SASL OAUTHBEARER, RabbitMQ token jako hasło). Rozwiązywane w pamięci przy starcie konsumenta. Po połączeniu temat musi istnieć, kolejka jest deklarowana pasywnie.
7. SOAP (`soap.py`): koperta 1.1/1.2 na `/api/soap/{token}` (token i autoryzacja jak webhook), zawartość operacji z `Body`
   to ładunek JSON (ten sam kształt co JSON webhooka), odpowiedź w kopercie z `eventId` albo SOAP Fault.
   **Kontrakt** (`config.contract`, `contract.py`, nieobowiązkowy): `{source: manual|wsdl, namespace, operations: [{name,
   namespace, response, fields}], wsdl?}`. Z operacji powstaje WSDL document/literal (SOAP 1.1 i 1.2), a własny WSDL
   wychodzi pod `?wsdl` bez zmian poza adresem. Z kontraktem nieznana operacja, brak pola i zły typ dają Fault, typy pól
   nadaje kontrakt (tekst „007” zostaje tekstem), przy kilku operacjach ładunek ma `soap_operation`. Granice: WSDL do
   500 KB, XSD wgrywa się razem z WSDL (`contract.xsd`, do 30 plików, 2 MB),
   dopasowanie po nazwie z `schemaLocation`, potem po przestrzeni nazw, **serwer nigdy niczego nie pobiera**, parser bez
   DTD i encji. Wystawiane pliki wskazują na `?xsd=N`. `wsdl:import` nieobsługiwany, atrybuty XML nie są sprawdzane, odpowiedź to zawsze potwierdzenie
   (`eventId`, `duplicate`) pod nazwą elementu odpowiedzi z WSDL, nie wynik procesu.
8. Stan słuchacza (`listener_state`, `listener_since`) zapisuje konsument w bazie, bo API może obsłużyć inny węzeł niż ten,
   który trzyma konsumenta. Start/stop = `enabled` (`POST /{id}/start|stop`), konsument reaguje w najbliższym cyklu pętli.
9. Pętla (`loop`) i konsumenci Kafki działają tylko na węźle „primary” (`app/api/internal.py`).
10. **Dziennik zdarzeń nie gubi śladu.** Każda wiadomość zostaje jako `TriggerEvent` ze statusem: `done` (przebiegi w `runs`),
    `failed` (powód w `error`, błąd danych lub procesu bez ponawiania, przejściowy do 5 prób), `unmatched` (żaden opublikowany
    proces nie czeka na zdarzenie), `rejected` (wiadomość nieprzyjęta, z powodem) albo `pending`. `failed` i `unmatched`
    można przetworzyć ponownie (`replay`), procesy już uruchomione z tego zdarzenia nie startują drugi raz.

11. **Opcje dla dostawców zdarzeń** (`inbound.py`, tylko webhook, domyślnie wyłączone): `verify` (GET na adresie odsyła
    `challenge_param`, po sprawdzeniu `token_param == token`), `signature` (HMAC surowej treści, sekret z poświadczenia
    `api_key` albo `bearer`), `response_status` 200/202/204, `split` (ścieżka listy, każdy element to osobne zdarzenie),
    `dedupe` (pole elementu jako klucz idempotencji, ważniejsze od nagłówka). Testowe zdarzenie przechodzi `split` i
    `dedupe`, bez podpisu. Przykład Facebook Lead Ads: `hub.challenge`, `hub.verify_token`, `X-Hub-Signature-256` z
    `sha256=`, 200, `entry.changes`, `value.leadgen_id`.

12. **Z zewnątrz przez most** (`bridge/`, osobna aplikacja): `config.external` (webhook, SOAP). Most przekazuje tylko na
    `/api/bridge/…`, gdzie usługa bez tej flagi odpowiada jak nieznany adres, a token OAuth dostaje wyłącznie jej klient.
    Nowy publiczny adres wyzwalacza dopisz też w `ROUTES` w `bridge/abpm_bridge/app.py`.

13. **Formularz** (`kind = form`, `formtrigger.py`): usługa trzyma `config = {form, process_id, mapping, login_required, intro, done_message}`
    i token jak webhook. Strona `/public/form/{token}` (SPA, ścieżka `/public/` omija bramkę logowania) pobiera definicję z
    `GET /api/public-forms/{token}`, a zatwierdzenie to `POST` z `values` i `submission_id`. Dozwolone pola: tekst, liczba, data,
    tak/nie, wybór, informacja i pusta linia. Odpowiedź przechodzi `forms.validate_values` (422 z polami), trafia do dziennika jako
    zdarzenie (przy `login_required` z `_submitted_by`) i uruchamia opublikowany proces `process_id` jako jego właściciel usługi.
    Nieopublikowany proces = zdarzenie `unmatched`. Limit 20 wysłań na minutę z jednego adresu. Przez most formularz nie jest
    dostępny.

    `config.json_keys` (klucz pola → nazwa, tylko gdy jest API) zmienia nazwy pól w body API, w OpenAPI i w ścieżkach
    błędów. Zdarzenie i proces dostają klucze pól. Strona formularza zawsze wysyła klucze pól.

14. **Rozmowa w formularzu** (`config.conversation`, `conversation.py`, tylko strona formularza, także przez most): po
    zatwierdzeniu strona odpytuje `GET /api/public-forms/{token}/answers/{event_id}` (stan `working` z loaderem, `manual`
    gdy proces stoi w zadaniu człowieka albo w naprawie i wtedy pokazuje `manual_message`, `done` z odpowiedzią, `failed`).
    Odpowiedź to ostatni tekst wyniku procesu, pliki i linki z jego kroków (`GET …/answers/{event_id}/files/{artifact_id}`,
    zawsze jako załącznik i tylko plik wymieniony w odpowiedzi). Kolejne pytanie to `POST` z `continue_from` (id zdarzenia
    poprzedniego pytania): serwer sam buduje historię z poprzednich zdarzeń i wyników (`payload._conversation`, nigdy z
    przeglądarki), wymaga gotowej odpowiedzi (409), pilnuje limitu `max_turns` (0 bez limitu, najwyżej 50, 429) i dopisuje
    rozmowę do treści zadania oraz do parametru `history_param`. `followup_field` to jedyne pole kolejnych pytań, reszta
    odpowiedzi zostaje z pierwszego. Przy formularzu bez logowania agent dostaje ostrzeżenie, że treść pisze osoba spoza
    firmy (dane, nie polecenia). Zdarzenie z innego formularza nie przedłuża rozmowy ani nie daje odczytu (404), przy
    logowaniu rozmowę czyta tylko jej autor. Zabezpieczenie danych to zwykły proces: `object_read` z filtrami z pól
    formularza, bramka `gate` na `data:<krok>.liczba`, a przy braku pewności krok `manual`.

15. **Zdarzenia z dodatku** (`kind = addon`, `config = {addon, source, label, path}`): `Triggers.addon_stream` (podłącza A42 na
    węźle „primary”) daje strumień ładunków, `_consume_addon` zapisuje je jak wiadomości z kolejki. Rodzaju nie ma w `KINDS`,
    bo usługę zakłada tylko dodatek, a `update_service` zostawia jej `config` bez zmian.
16. **Strona** (`kind = page`, `page_routes.py`): jedna usługa na stronę (`page_id`), bez zdarzenia i procesów. Stan linku, zgody i urządzeń
    trzyma `pages` (`page_publications`, jedyne źródło prawdy, `enabled` usługi nic tu nie znaczy). Wymaga `object.manage` i właściciela
    albo administratora, także do odczytu (odpowiedź niesie link). Usunięcie wyłącza link i urządzenia. Migracja `0137`.
17. **Rekord zewnętrzny** (`kind = record`, `records.py`): jedna usługa na obiekt zewnętrzny (`object_id`, unikalne). Zakłada ją
    i usuwa obiekt przez `sync` (pole `changed_field` w źródle obiektu, hak `objects.EXTERNAL_HOOKS`), dlatego rodzaju nie ma w
    `KINDS`, a `DELETE` odmawia (422). Człowiek zmienia nazwę, zdarzenie, włączenie i `config.interval_minutes` (1 do 1440).
    `Triggers.record_tick` odpytuje usługi po terminie (przejęcie atomowe w `record_watch_state`, migracja `0153`). Pierwsze
    odpytanie tylko zapamiętuje najnowszą datę zmiany (`mark`) i rekordy z tą datą (`seen`). Kolejne czytają rekordy od `mark`
    włącznie, najwyżej 200, i każdy nowy publikuje zdarzenie z polami rekordu, `rekord_id`, `obiekt`, `zmieniono` (klucz
    idempotencji `id|data`). Ponad 200 rekordów z jedną datą zatrzymuje usługę z `last_error`. Dane z zewnątrz, więc zdarzenie
    nie ma czystego pochodzenia.

## (d) Granice
- Kafka: bez Kerberos i mTLS (certyfikat klienta); brak natywnego CDC bazodanowego (zmiany z CDC wchodzą przez webhook/Kafka, np. Debezium).
- Limit 300 zdarzeń/min na odbiornik liczony w pamięci węzła; rozmiar ładunku do 256 KB.
- Parametry startu: stała albo `{"event": "pole.zagnieżdżone"}` z ładunku. Start bez logowania ze strony zewnętrznej to webhook (formularza zewnętrznego już nie ma).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/triggers`

## Testowe zdarzenie
`POST /trigger-services/{id}/test-event` wysyła testowe zdarzenie tą samą drogą co webhook. Do procesu trafia pełny JSON zdarzenia.

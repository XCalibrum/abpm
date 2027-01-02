# CHANGELOG — A19 triggers

## 0.41.1 (2027-01-02)
- Manifest deklaruje zależność od `objects`.

## 0.41.0 (2027-01-01)
- Usługa „Rekord zewnętrzny” (`kind = record`): zakłada ją pole daty zmiany obiektu zewnętrznego, odpytuje go co kilka
  minut i dla każdego zmienionego rekordu publikuje zdarzenie. Stan odpytywania w `record_watch_state` (migracja `0153`).

## 0.40.0 (2026-12-31)
- Lista usług rozróżnia dodatki: osobny kafelek filtra na każdy dodatek (`addon:<id>`, `kind=addon` nadal obejmuje
  wszystkie), a na kafelku usługi nazwa i ikona dodatku.
- Edycja usługi z dodatku ma sekcje „Podstawowe informacje” i „Konfiguracja” jak pozostałe rodzaje.

## 0.39.0 (2026-12-31)
- Formularz gościa: `_guest.id` (id w katalogu gości) zamiast `_guest.record_id`.

## 0.38.0 (2026-12-30)
- `event_runs`: przebiegi uruchomione przez zdarzenie o danym kluczu (dla dodatków).

## 0.37.0 (2026-12-29)
- Dane zalogowanego gościa w wiadomości dla agenta stoją pod ostrzeżeniem o treści niezaufanej.
- Formularz po wylogowaniu i po wygaśnięciu sesji gościa czyści wpisane wartości i rozmowę (wspólny komputer).

## 0.36.0 (2026-12-29)
- Formularz gościa z rekordu: pola wskazane przez właściciela są wypełnione, proces dostaje `_guest.record_id`.

## 0.35.0 (2026-12-29)
- Formularz: dostęp `access` = `open`, `login` albo `guest` (gość z kodem, A52). Trasy `POST /api/public-forms/{token}/guest/code|login|logout`, sesja w nagłówku `X-XBPM-Guest`, własne rozmowy i pliki gościa, `_guest.email` i `_guest.name` w mapowaniu parametrów.

## 0.34.0 (2026-12-29)
- `DELETE_HOOKS` (co znika razem z usługą, także razem ze stroną) i `stored_token` w publicznym API.

## 0.33.0

- Rodzaj usługi „Strona” (`kind = page`, jedna na stronę, `page_id`): link publiczny, zgoda, adresy ramki, paczka i urządzenia. Trasy pod `/api/trigger-services/{id}` wymagają `object.manage` i prawa edycji usługi (właściciel albo administrator). Usunięcie wyłącza link i odwołuje urządzenia. Nie da się jej włączyć ogólnymi przełącznikami ani narzędziem agenta.
- Migracja `0137` zakłada usługi dla stron, które miały link albo urządzenia.

## 0.32.0
- API formularza: własny „Klucz w JSON” dla pola (`config.json_keys`). Pola dodane w formularzu dostają przy zapisie klucz z etykiety.

## 0.31.1
- Publiczny formularz w trybie rozmowy: licznik pytań widać dopiero przy 3 i mniej, jako kropki obok przycisku z podpisem.

## 0.31.0
- Pliki XSD obok WSDL (`contract.xsd`): typy z kilku przestrzeni nazw, `GET /api/soap/{token}?xsd=N`, `schemaLocation` przepisane na adresy XBPM, brakujący plik to błąd z nazwą. Serwer niczego nie pobiera, XML bez DTD i encji, limity 500 KB na plik, 30 plików, 2 MB razem. Lista usług nie niesie treści plików. Most daje plikom SOAP `Content-Security-Policy` z `sandbox`.

## 0.30.0
- Kontrakt odbiornika SOAP (`config.contract`, `contract.py`): operacje wyklikane (WSDL tworzy XBPM) albo własny WSDL. `GET /api/soap/{token}?wsdl`, kontrola operacji i pól (SOAP Fault), typy pól w ładunku, przykład usługi z pól kontraktu, test kopertą (`GET …/soap-example`, `POST …/test-soap`, `POST /trigger-services/soap-contract`). Most przepuszcza GET na adresie SOAP.

## 0.29.0
- Zdarzenia z dodatku: `_dedupe` w ładunku jako klucz idempotencji i `_waiting` jako powód, dla którego słuchacz czeka (nowy stan słuchacza `waiting`).

## 0.28.0
- `addon_enabled`: usługa z wyłączonego dodatku nie nasłuchuje i pokazuje to w stanie.

## 0.27.0 — 2026-12-27
- `GET /api/trigger-services`: strony, szukanie, foldery, litery i sortowanie jak na liście agentów, filtry `kind`, `event`, `has_event`, `ids`. Uprawnienia w SQL. Bez `limit` wszystkie.

## 0.26.1 — 2026-12-26
- Indeks dziennika zdarzeń po usłudze i czasie (migracja `0122`).

## 0.26.0 — 2026-12-26
- Rodzaj `addon`: zdarzenia daje dodatek (np. urządzenie w UDM). Usługę zakłada tylko dodatek (`save_addon`), a ekran usług i Budowniczy zmieniają nazwę, zdarzenie i stan, nie źródło. Słuchacz, dziennik, ponawianie i testowe zdarzenie jak w innych rodzajach.
- Ekran testowego zdarzenia wypełnia treść przykładem usługi.

## 0.25.0 — 2026-12-26
- Formularz za logowaniem startuje proces z danymi zaufanymi, publiczny z obcymi (etykiety pochodzenia, A46).

## Niewydane
- Konsumenci Kafki i RabbitMQ: cykl co 15 s porównuje wersję poświadczenia bez otwierania sekretu, więc audyt `credential.use` powstaje tylko przy uruchomieniu konsumenta. Zmiana sekretu albo ustawień poświadczenia nadal go restartuje.
- Rozmowa w formularzu: parametr `history_param` przy pierwszym pytaniu dostaje informację, że wcześniejszej rozmowy nie ma, więc może być wymagany (wcześniej pusty wymagany parametr kierował start do naprawy).
- Rozmowa w formularzu (`config.conversation {enabled, max_turns, followup_field, history_param, manual_message}`): `GET /api/public-forms/{token}/answers/{event_id}` (loader, odpowiedź, pliki, kontakt ręczny), `GET …/files/{artifact_id}`, `continue_from` w `POST /api/public-forms/{token}` z historią budowaną przez serwer i limitem pytań. Formularz bez logowania dodaje do zadania agenta ostrzeżenie o treści z zewnątrz. Wymaga A17.
- Kafka: hasło SASL PLAIN bez TLS jest odrzucane (`triggers.kafka_plaintext`), chyba że broker jest na tym samym hoście. SCRAM bez TLS zostaje dozwolony.
- Podpis webhooka z czasem (`signature.timestamp_header`, `timestamp_format` `dot` albo `slack`): HMAC obejmuje czas z nagłówka, żądanie spoza 5 minut odpada, więc nagranego żądania nie da się powtórzyć. Usługa po tokenie szukana w SQL, bez wczytywania wszystkich usług.
- `sign_jwt` i `verify_jwt` (klucze ES256 XBPM dla innych odbiorców, np. API zewnętrzne z `aud` = `xbpm-ext`) oraz `AuthRejected` w publicznym API.
- Konsumenci Kafki i RabbitMQ oraz test połączenia sprawdzają adres brokera według `OutboundPolicy`.
- Formularz publiczny: wygląd strony `config.theme`, `ocean` (domyślny: morze, nagłówek z logo XBPM, ośmiornica w rogu, stopka „Działa na XBPM”) albo `plain`. Na stronie publicznej pola tekstowe nie mają asystenta AI (wymaga logowania).
- Formularz publiczny: limit wypełnień na cały formularz (60 na minutę, 600 na godzinę) obok limitu z jednego adresu.
- `check_credentials`: poświadczenie brokera podpina tylko jego właściciel, także po zmianie adresu brokera (`bootstrap_servers`, `url`).

## 0.23.1 — 2026-12-17
- Zdarzenie przetwarzane w tle nie uruchamia procesu drugi raz, gdy w tym samym czasie bierze je `retry_pending` (blokada na zdarzenie w węźle).

## 0.23.0 — 2026-12-16
- Ekran usługi „Formularz”: proces do uruchomienia w wyróżnionym polu z odnośnikiem i powodem, dla którego nie wystartuje. „Parametry procesu”, „Udostępnianie” i „Adresy” to zwijane karty. Bez listy „Procesy ze zdarzeniem”.

## 0.22.0 — 2026-12-16
- API formularza można wołać ze skryptu na innej stronie (CORS): `config.origins` to lista stron (`schemat://host[:port]`, najwyżej 20). Tylko one dostają zgodę przeglądarki, także w odpowiedzi na `OPTIONS` i przy błędach pól. Most przepuszcza `OPTIONS` i nagłówki `Access-Control-*`, a ogólny CORS aplikacji nie dotyczy `/api/form-api` ani `/api/bridge/form-api`.

## 0.21.0 — 2026-12-16
- Formularz można udostępnić jako stronę, API albo oba (`config.channels`: `form`, `api`, `both`, bez wyboru `form`). `POST /api/form-api/{token}` przyjmuje obiekt JSON z polami (nagłówek `Idempotency-Key`), `GET …/openapi.json` opisuje je w OpenAPI 3.1. Autoryzacja API jak w webhooku (`config.auth`). Formularz z logowaniem i API wymaga OAuth.
- Formularz może być dostępny z zewnątrz (`config.external`, tylko bez logowania na stronie). Most serwuje własną stronę `/public/form/{token}` i przekazuje `/api/public-forms` oraz `/api/form-api`.

## 0.20.0 — 2026-12-15
- Rodzaj `form`: formularz z polami wystawiony pod `/public/form/{token}` (bez logowania albo z logowaniem, `config.login_required`). `GET/POST /api/public-forms/{token}`: odpowiedź jest sprawdzana jak w zadaniu manualnym, zapisana jako zdarzenie (idempotencja po `submission_id`) i uruchamia proces z `config.process_id`, a pola trafiają do parametrów wg `config.mapping` (bez mapowania pole o tym samym kluczu). Przebieg ma źródło `web_form`.

## 0.19.0 — 2026-12-14
- Most włącza się w Ustawieniach. Wyłączony: `/api/bridge/…` odpowiada 404, UI nie pokazuje opcji „z zewnątrz” (`GET /trigger-services/bridge`). Adres z Ustawień ma pierwszeństwo przed `ABPM_BRIDGE_PUBLIC_URL`.

## 0.18.0 — 2026-12-14
- Dostępność z zewnątrz przez most (`bridge/`): `config.external` dla webhooka i SOAP, `set_external`. Ścieżki `/api/bridge/…` (hooks, soap, oauth/token, oauth/jwks) wpuszczają tylko takie usługi. Adres mostu z `ABPM_BRIDGE_PUBLIC_URL` (`public_base` w odpowiedziach z adresem).

## 0.17.0 — 2026-12-14
- Webhook: opcje dla dostawców zdarzeń (np. Facebook Lead Ads): potwierdzenie adresu żądaniem GET, podpis HMAC treści z sekretem z sejfu, kod odpowiedzi 200/202/204, rozbicie paczki na osobne zdarzenia i pole chroniące przed duplikatem. Wszystkie domyślnie wyłączone.

## 0.16.0 — 2026-12-08
- Harmonogram to zwykłe zdarzenie: ma `event_name`, `config = {cron}`, procesy czekają na nie bloczkiem „Zdarzenie” (migracje `0063`, `0064`). Pole zdarzenia typu obiekt może wypełnić parametr „Rekord obiektu”.

## 0.15.0 — 2026-12-08
- Harmonogram uruchamia wiele procesów: `config = {cron, processes: [{process_id, params}]}` (migracja `0060`). Nieopublikowany proces zostawia wpis `unmatched` z nazwą, pozostałe startują. `processes` usługi ma `inactive` (`unpublished`, `draft`).

## 0.6.1 — 2026-12-02
- Tabela z listy obiektów zdarzenia: kolumny parametru są szukane w wierszu po kluczu albo etykiecie, także w zagnieżdżonych obiektach (`ProductId.IBAN`), a `{"event": "lista", "columns": {"kolumna": "a.b"}}` wskazuje ścieżki wprost. Wiersze bez dopasowanych wartości odpadają, więc tabela nie zostaje po cichu pusta (`[{}]`).

## 0.6.0 — 2026-12-02
- Status zdarzenia `repair` (czeka na decyzję asystenta napraw), `start_failure_hooks`, `repair_done`. Błąd danych przy starcie trafia do asystenta zamiast od razu do `failed`.

## 0.14.0 — 2026-12-01
- Harmonogram to rodzaj usługi wyzwalającej `schedule` (bez nazwy zdarzenia): `config = {cron, process_id, params}`, walidacja cronu (`triggers.cron`), procesu (istnieje, nie jest pomocniczy, `triggers.schedule_process`) i parametrów (klucze z parametrów wejściowych procesu, `triggers.schedule_params`). Pozostałe rodzaje wymagają nazwy zdarzenia (`triggers.event_name`).
- `ScheduleState` per usługa (`service_id`, migracja `0054`). Każde uruchomienie to `TriggerEvent` z parametrami w `payload` i źródłem `schedule:<termin>` albo `now:<id>`, więc dziennik, ponowne przetworzenie i liczniki działają jak dla zdarzeń. Proces nieopublikowany albo usunięty daje `unmatched` z powodem.
- `POST /trigger-services/{id}/run-now` (uruchomienie poza terminem), `GET /trigger-services/cron-preview?expr=` (trzy najbliższe terminy i strefa), pole `schedule` (`next_at`, `prev_at`, `last_at`, proces) na liście i w szczegółach usługi.
- Migracja `0054`: procesy ze startem „Harmonogram” dostają usługę „Harmonogram: <proces>” z tym samym cronem i parametrami, ich bloczek startowy staje się ręczny.
- UI: rodzaj „Harmonogram” w formularzu (cron z wzorami i podglądem terminów, wybór procesu, formularz jego parametrów), kafelek z pierścieniem odliczania, ekran z dużym odliczaniem i „Uruchom teraz”, „Dziennik uruchomień”.

## 0.13.0 — 2026-12-01
- Ślad każdej wiadomości w dzienniku zdarzeń: nowe statusy `unmatched` (żaden opublikowany proces nie czeka na zdarzenie, wcześniej cichy `done` bez przebiegu) i `rejected` (wiadomość nieprzyjęta: RabbitMQ spoza JSON, za duży ładunek, ponad limit, brak autoryzacji, zła koperta SOAP; zapis z powodem, najwyżej 20 na minutę na usługę).
- Błąd danych albo procesu przy starcie (`DomainError` 4xx, np. brak wymaganego parametru) kończy zdarzenie od razu jako `failed` z powodem i szczegółami. Ponawiane są tylko błędy przejściowe.
- `POST /trigger-services/{id}/events/{eid}/replay` i `POST …/events/replay` (wszystkie nieudane i bez odbiorcy): ponowne przetworzenie po poprawieniu procesu, uruchomione już procesy nie startują drugi raz. `queue_replay` (dla Budowniczego) oddaje zdarzenia pętli.
- `GET …/events`: filtr `status`, `total`, `source` (temat:partycja:offset, amqp:id, klucz idempotencji), `started` z nazwą procesu, `processed_at`. Lista usług i usługa mają `events` = liczniki z 24 h wg statusu i czas ostatniej wiadomości.
- Mapowanie ze zdarzenia: pole tabeli przyjmuje listę obiektów, liczba albo wartość logiczna do pola tekstowego staje się tekstem. Puste odwołanie `{"event": ""}` to uwaga procesu `processes.trigger_param_event`.
- UI: dziennik zdarzeń na żywo (co 3 s) z filtrem statusu, licznikiem, „Pokaż kolejne”, rozwijaną treścią i przyciskami „Przetwórz ponownie”. Panel z ostatnią wiadomością i licznikami w formularzu usługi, liczniki na kafelku.
- Budowniczy: `builder_list_trigger_events`, `builder_replay_trigger_events`.
- `GET /trigger-services/event-sample`: bez wklejonego przykładu zwraca ostatnią przyjętą wiadomość zdarzenia (podpowiedzi pól w procesie działają od razu dla Kafki i RabbitMQ).

## 0.12.0 — 2026-11-30
- Stan „błąd” słuchacza dopiero po `FAIL_LIMIT` (3) nieudanych próbach z rzędu, wcześniej „łączenie”.
- `POST /trigger-services/reconnect`: znacznik `retry` w bazie budzi konsumentów czekających na kolejną próbę (działa też, gdy konsument jest na innym węźle). Lista usług woła to przy wejściu i co 30 s, a stan odświeża co 5 s (`FolderView.refreshMs`).

## 0.11.0 — 2026-11-30
- Kafka i RabbitMQ: adres serwera, TLS i CA zostają w usłudze, uwierzytelnienie to poświadczenie ogólne A06: login i hasło (`basic`, w Kafce SASL PLAIN albo SCRAM wg `sasl_mechanism`), stały token (`bearer`) albo OAuth2 client credentials (token z adresu tokenu w poświadczeniu, `TokenCache` z A07). Token idzie do Kafki jako SASL OAUTHBEARER, a do RabbitMQ jako hasło (wtyczka OAuth 2). Kafka: `tls` zamiast `security_protocol` (stary zapis działa dalej).
- Słuchacz sprawdza po połączeniu, czy temat istnieje (Kafka), a kolejkę deklaruje pasywnie (RabbitMQ, niczego nie zakłada). Brak = stan „błąd” z komunikatem.
- UI: wybór poświadczenia (login i hasło, token, OAuth2, ponowny klik odznacza), mechanizm SASL tylko przy loginie i haśle, przełącznik „Szyfrowanie TLS” z polem CA.

## 0.10.0 — 2026-11-30
- Stan słuchacza Kafki i RabbitMQ: kolumny `listener_state` (`connecting`, `connected`, `error`) i `listener_since` (migracja 0050) zapisuje konsument. `to_dict` zwraca `listener` = `{state, since, error}` ze stanem `stopped` dla wyłączonej usługi. `POST /trigger-services/{id}/start` i `/stop` włączają i wyłączają usługę (`set_enabled`).
- UI: na ekranie usługi Kafka/RabbitMQ sekcja „Stan” z kropką (zielona połączony, żółta łączenie albo zatrzymany, czerwona błąd), odświeżana co 3 s, z przyciskiem Start albo Stop. Zniknął przycisk „Sprawdź połączenie” i przełącznik „Włączona” przy edycji słuchacza. Kafelek pokazuje stan. Rodzaje nazwane „Temat (Kafka)” i „Kolejka (RabbitMQ)”.
- Budowniczy: `builder_set_trigger_running`, `builder_list_triggers` zwraca `listener`.

## 0.9.0 — 2026-11-28
- Odbiornik SOAP (`kind = soap`): adres `/api/soap/{token}` z tokenem jak webhook (pokazanie, rotacja, OAuth, testowe zdarzenie, przykład z ostatniego żądania). Koperta SOAP 1.1 albo 1.2 (`defusedxml`), zawartość operacji z `Body` bez przestrzeni nazw staje się ładunkiem JSON (liczby i `true`/`false` zamienione, liczby z wiodącym zerem zostają tekstem, `xsi:nil` = `null`, powtórzone elementy = lista). Odpowiedź to koperta `<{operacja}Response>` z `eventId` albo SOAP Fault (błędny XML 422 bez zapisu zdarzenia, nieznany token 404, brak autoryzacji 401).
- `Triggers.shutdown` zatrzymuje też przetwarzanie zdarzeń w tle (zdarzenie wraca jako czekające), kontener woła je przed zamknięciem bazy. Odstęp ponownego łączenia konsumentów to `Triggers.retry_delay` (test RabbitMQ nie podmienia już globalnego `asyncio.sleep`, co rozpędzało pętle w tle i wieszało pytest przy zamykaniu).

## 0.8.0 — 2026-11-28
- Wyzwalacz RabbitMQ (`kind = rabbitmq`, `aio-pika`): adres `amqp://`/`amqps://` bez hasła, login i hasło z poświadczenia `basic`, kolejka (trwała), opcjonalnie exchange i routing key, prefetch 1 do 1000. Konsument tylko na węźle prowadzącym pracę w tle (jak Kafka), ponowne łączenie z rosnącym odstępem (do 60 s), `ack` po zapisaniu zdarzenia, klucz idempotencji z `message_id`. Treść, która nie jest JSON, jest odrzucana bez ponowienia (`reject`) z wpisem audytu `trigger.message_rejected`. `POST /trigger-services/check-rabbitmq` sprawdza połączenie i kolejkę. Przykładowe żądanie działa jak dla innych rodzajów.

## 0.7.0 — 2026-11-28
- Przykładowe żądanie usługi (`config.sample`: treść JSON, plik albo lista plików z nazwą, typem i rozmiarem): `PUT /{id}/sample`, `POST /{id}/sample/from-last` (ostatnie żądanie jako przykład), `GET /event-sample?event=` (ładunek dla drzewa pól startu procesu). Webhook przyjmuje `multipart/form-data`: pola tekstowe pod swoimi nazwami, pliki w magazynie plików (A25) jako `file` albo `files` (`{"$file": …}`), limit jak dla plików. Edycja usługi nie gubi przykładu. Publiczne `list_services`, `delete_service`, `set_sample`, `KINDS`.

## 0.7.0 — 2026-11-25
- Usługi wyzwalające w folderach (`folder_scope` `triggers`, migracja `0045`): `folder_id` w odpowiedzi i `PATCH /api/trigger-services/{id}/meta`.

## 0.6.0 — 2026-11-25
- `POST /api/trigger-services/{id}/test-event`: testowe zdarzenie z ręcznie wpisanym JSON tą samą drogą co webhook (limity, idempotencja, start procesów), tylko webhook i uprawnienie do usług wyzwalających. Do procesu dociera pełny JSON zdarzenia (`source.payload`).

## 0.5.0 — 2026-11-25
- XBPM jako serwer OAuth dla webhooków (tryb `oauth_internal`, migracja `0041`): klienci per usługa (`/trigger-services/{id}/clients`, sekret widoczny raz, w bazie skrót), `POST /api/oauth/token` (client credentials, formularz albo Basic, limit 30 prób/min na klienta), tokeny JWT ES256 na godzinę z `aud` = id usługi, `GET /api/oauth/jwks`, rotacja klucza `POST /trigger-services/oauth/rotate-key` (stare tokeny działają dalej), usunięcie klienta od razu odcina jego tokeny.
- Kafka: `security_protocol` (PLAINTEXT, SSL, SASL_PLAINTEXT, SASL_SSL), `sasl_mechanism` (PLAIN, SCRAM-SHA-256/512), `credential_id` (poświadczenie `basic`, hasło tylko w pamięci konsumenta), `ca_pem`; zmiana hasła w poświadczeniu restartuje konsumenta, poświadczenie w użyciu nie da się usunąć.
- `address_available` w odpowiedzi: webhook sprzed zapamiętywania tokena jest oznaczony na liście.

## 0.4.0 — 2026-11-25
- Autoryzacja webhooka tokenem OAuth z zewnętrznego IdP (`config.auth`, tryb `oauth_external`): JWT z JWKS (RS/PS/ES), `iss`, `aud`, `exp`, opcjonalne scope, odkrywanie przez `.well-known`, test `POST /trigger-services/check-auth`. Domyślnie nadal sam token w adresie.

## 0.3.1 — 2026-11-24
- Wyzwalacze zdarzenie i cron czytają opublikowaną definicję procesu.

## 0.3.0 — 2026-11-24
- Token webhooka zapisany też zaszyfrowany (`GET /trigger-services/{id}/token` pokazuje adres ponownie, starsze usługi mają tylko skrót), szczegóły usługi zawierają `processes` nasłuchujące zdarzenia.

## 0.2.0 — 2026-11-24
- Parametry startu ze zdarzenia z pól ładunku (`event_params`), źródło startu w przebiegu (zdarzenie/harmonogram), limit 300 zdarzeń/min na odbiornik.

## 0.1.0 — 2026-11-24
- Usługi wyzwalające: webhook i Kafka, dziennik zdarzeń z idempotencją i ponawianiem, harmonogram cron w bazie (odporny na restart i drugi węzeł).

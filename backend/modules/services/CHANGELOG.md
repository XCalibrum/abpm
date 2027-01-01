# CHANGELOG — A07 services

## 0.29.0 (2027-01-01)
- Łącznik może podać `catalog` i `check_catalog`: polecenia listy tabel i kolumn, które administrator zmienia dla całego systemu (`PUT /services/connectors/{id}/catalog/{polecenie}`, wartości w `conn.extra["catalog"]`).

## 0.28.0 (2027-01-01)
- Interfejs obiektu zewnętrznego (`interfaces.py`): operacje zwykłej usługi przypisane do metod (lista ze stronami, wyszukiwanie, CRUD). API `/services/object-interface`, `/services/{id}/interfaces`, filtr `format=object_source`.
- Port `object_interface` dodatku, `save_interface`, `ServiceGateway.connection` także dla usługi z interfejsem.

## 0.27.0 (2027-01-01)
- `POST /services/{id}/assist-query`: AI pisze zapytanie z nazw tabel i kolumn, bez danych, a łącznik sprawdza wynik (`query_help.py`).
- Łącznik może podać `ai_guide`, `commands` i `hints`.

## 0.26.1 (2027-01-01)
- Dowolne zapytanie i spis tabel (`/query`, `/resources`) tylko dla osoby, która może edytować usługę.

## 0.26.0 (2027-01-01)
- `GET /services?format=`: usługi jednego rodzaju. Łącznik może podać `keywords`, czyli słowa języka do podpowiedzi w edytorze.

## 0.25.0 (2027-01-01)
- Łącznik obsługuje wiersze (`select`, `aggregate`, `insert`, `update`, `delete`) dla obiektów zewnętrznych.

## 0.24.0 (2027-01-01)
- Port łączników (`connectors.py`): usługa systemu z dodatku, np. bazy danych (`format` = `connector`). Środowisko ma wtedy `options`, a adres z nich wynika.
- Operacja `protocol: "query"`: zapytanie zapisane, podane przy wywołaniu albo lista tabel. Parametry są wiązane, a `read_only` ustala łącznik z treści.
- `GET /services/connectors`, `POST /services/connectors/{id}/check`, `GET /services/{id}/resources`, `GET /services/{id}/resources/describe`, `POST /services/{id}/query` (próba, tylko odczyt).

## 0.23.0 (2026-12-31)
- Sprawdzenie połączenia wskazanego środowiska (`POST /services/{id}/test?environment=`).

## 0.22.0 (2026-12-31)
- Środowiska mają `enabled`. Wywołanie przyjmuje `environment` (puste = domyślne), pamięta je poczekalnia, dziennik skutków i ślady odczytu.

## 0.21.0 (2026-12-31)
- Środowiska `integration` i `preproduction` obok `test` i `production`. Starsze usługi mają je puste.

## 0.20.0 (2026-12-31)
- Stałe nagłówki: `settings.headers` usługi i `headers` operacji (operacja wygrywa, bez sekretów i nagłówków połączenia).
- Metody HEAD i OPTIONS (tylko czytają). Ich wynikiem są nagłówki odpowiedzi.

## 0.19.1 (2026-12-30)
- Port `ToolWatch`: usuwanie i powłoka przy obcej treści.

## 0.19.0
- `ServiceGateway.addon_mcp`: serwery MCP obsługiwane przez dodatki. Formularz serwera MCP z dodatku pokazuje narzędzia i użycie, a zmiany odsyła do dodatku.

## 0.18.0
- `ServiceGateway.mcp_blocked`: powód blokady serwera MCP.

## 0.17.1 — 2026-12-27
- Ucięta odpowiedź tekstowa ponad 100 tys. znaków ma dopisek z liczbą pokazanych i wszystkich znaków.

## 0.17.0 — 2026-12-27
- Pole `control` operacji: człowiek poprawia zgadnięte argumenty sterujące. Port `ToolWatch` rozszerzony o barierę (`Gate`, `gate_agent`, `seal`).

## 0.16.0 — 2026-12-26
- Pole `hold_minutes` operacji nieodwracalnej (domyślnie 0, wyłączone) i port `EffectHold`: wywołanie z przebiegu trafia do poczekalni A41, a `ServiceGateway.call(release=...)` wysyła je później.
- Nienawiązane połączenie nie jest już skutkiem „niepewnym”, bo żądanie nie wyszło.

## 0.15.0 — 2026-12-26
- Port `EffectJournal` ma dwa kroki: `begin` przed wysłaniem i `finish` po odpowiedzi (wcześniej jedno `record` po wywołaniu).

## 0.14.0 — 2026-12-25
- Pole `fresh_seconds` operacji odczytu (domyślnie 0, wyłączone), `ServiceGateway.read` i port `TraceStore`: wspólne odczyty agentów (A44). Zapis w usłudze zeruje jej ślady, zapis o niepewnym wyniku wstrzymuje je na 120 s.
- Port `ToolWatch` (`gateway.watch`, A46) i `control.py`: argumenty sterujące operacji zgadywane z nazw i schematu. Sama obserwacja.
- Ustawienie usługi `external_data` („Dane z zewnątrz”): odpowiedzi usługi liczą się jako obce. Pominięte w zapisie zostaje bez zmian.
- Bliźniak (A43): wywołanie operacji w przebiegu próbnym kończy się odmową `twin.unknown` („nieznane w bliźniaku”), także w trybie MOCK. Test połączenia i brokery odmawiają.

## 0.13.0 — 2026-12-25
- Pole `effect_class` operacji (odwracalny, odtwarzalny, wyrównywalny, nieodwracalny, nieustalony) i port `EffectJournal`: operacje zapisu z przebiegów trafiają do dziennika skutków (A41). `call` przyjmuje `step_run_id`.

## 0.12.0 — 2026-12-23
- Podpis SigV4 (`sigv4.py`, `SigV4Auth`): operacje usług z poświadczeniem `sigv4` są podpisywane przy wysyłaniu. `ServiceGateway.http_auth` (nagłówki albo podpisywacz). `credential_headers` odrzuca `sigv4`, więc nic nie wysyła żądania bez podpisu.

## Niewydane
- Kafka: SASL PLAIN albo token OAUTHBEARER bez TLS do brokera spoza hosta nie łączy się (`services.broker_plaintext`).
- Adres usługi z kluczem w parametrze (`?api_key=`, `?token=`) jest odrzucany (`services.url_secret`): klucz zapisuje się w Poświadczeniach jako parametr adresu.
- Adresy brokerów Kafka i RabbitMQ podlegają `OutboundPolicy` przed połączeniem (`check_broker_targets`).
- Poświadczenie usługi podpina tylko jego właściciel, także po zmianie adresu środowiska. Operację zapisującą cudzej usługi wywołuje z UI i podpina do skilla tylko właściciel usługi (`may_write`).

## 0.11.1 — 2026-12-14
- Usługi i MCP używają tokenu poświadczenia `oauth2_browser`.

## 0.11.0 — 2026-12-14
- Token OAuth2 można pobrać z sekretem klienta w nagłówku Basic (`client_auth` poświadczenia).

## 0.10.0 — 2026-12-01
- `POST /services` z `broker.destination` (temat albo kolejka) od razu zakłada operację `publikuj` (narzędzie agenta). Komunikaty bez nazw Kafka i RabbitMQ.
- Usługa publikująca do brokera: `format` `kafka` albo `rabbitmq`, adres w środowiskach (serwery Kafki `kafka://host:port,…` albo `amqp://`/`amqps://` bez loginu w adresie), `settings.broker` = `{kind, tls, ca_pem, sasl_mechanism}`. `POST /services` z polem `broker`.
- Operacja publikacji: `protocol` `kafka` (`broker.topic`) albo `amqp` (`broker.exchange`, `broker.routing_key`), `broker.key_field` (klucz z pola wiadomości), stałe `broker.headers`, `body_schema` wiadomości. Narzędzie agenta ma argumenty `body` (wymagany) i `key`. Usługa HTTP przyjmuje tylko REST, usługa brokera tylko publikację swojego rodzaju.
- `ServiceGateway.call` publikuje i czeka na potwierdzenie (Kafka `acks=all`, producent idempotentny, RabbitMQ publisher confirms). Wynik `{published, topic, partition, offset, key}` albo `{published, exchange, routing_key, message_id}`. Nagłówek `abpm-run-id` przy przebiegu. Wiadomość sprawdzana ze schematem przed wysyłką, MOCK nie wysyła. Każda próba w audycie `service.call` (z `published` albo `error`).
- Test połączenia usługi brokera: łączy się i sprawdza, czy tematy albo exchange operacji istnieją. Połączenia z brokerem są trzymane między wysyłkami (`BrokerPublisher`), błąd zamyka połączenie, `ServiceGateway.close` przy wyłączaniu serwera.
- `brokers.py`: wspólne `kafka_security_options` (TLS, SASL PLAIN/SCRAM, OAUTHBEARER), eksportowane też dla słuchaczy A19.

## 0.9.0 — 2026-11-28
- Parametr operacji: `label` (etykieta dla ludzi) obok `name` (nazwa API, bez zmian w wywołaniu). Pusta etykieta powstaje z `title` schematu (OpenAPI/WSDL), krótkiego opisu albo z nazwy (`customerNumber` daje „Customer number”), także przy odczycie starych usług. Opis argumentu narzędzia MCP zaczyna się od etykiety.

## 0.8.0 — 2026-11-26
- Odpowiedź binarna (obraz, PDF, archiwum, bajty bez poprawnego UTF-8) nie jest już dekodowana jako tekst. Brama zapisuje ją w magazynie plików (A25) i zwraca `body = {"$file": {id, name, content_type, size}}`. Nazwa pliku z ostatniego członu adresu (np. `404.jpg` z `https://http.cat/404`).

## 0.5.1 — 2026-11-25
- Wynik wywołania w trybie MOCK niesie `mock: true` i `mock_example` (nazwa użytego przykładu). Serwer MCP (A08) dokłada to do wyniku narzędzia, więc agent i dziennik przebiegu widzą, że to atrapa.

## 0.5.0 — 2026-11-25
- Import swaggera buduje `response_schema`, `response_example`, `error_schema` i `error_example` (z `example` albo ze schematu, `examples.py`), rozwiązuje `$ref` operacja po operacji (limit węzłów osobno na operację, liście schematu nie zamieniają się w obiekty). Nazwane przykłady MOCK `OperationDef.mock_examples` (nazwa, status, treść, reguła `when_field`/`when_equals`), wybór aktywnego w `settings.mock_active`, kolejność: wybór, reguła, pierwszy przykład. Status 4xx i 5xx daje `ok=false`.

## 0.4.0 — 2026-11-25
- Tryb MOCK usługi (`settings.mock`): operacja zwraca `response_example` (status 200), bez wywołania API i bez uwierzytelniania. Argumenty nadal są sprawdzane, brak przykładu daje błąd 409, test połączenia zgłasza tryb MOCK, audyt oznacza wywołanie jako mock.

## 0.3.1 — 2026-11-24
- Publiczne API: `create_service`, `add_operation`, `update_operation`, `load_definition` (dla Budowniczego A21).

## 0.3.0 — 2026-11-24
- Parametr operacji: `style` listy w zapytaniu (`csv` = `hourly=a,b`, `repeat` = `id=3&id=5`) i `fixed` (stała wartość, niewidoczna dla agenta). Wywołanie sprawdza argumenty względem schematu (typ, lista dozwolonych, zakres, długość) i zwraca czytelny błąd zamiast wysyłać zły adres.
- Gotowe usługi (`GET /services/templates`, `POST /services/templates/{id}`): Open-Meteo (prognoza, DWD ICON; produkcja = customer-api) i restful-api.dev.

## 0.2.0 — 2026-11-24
- Usługi mają środowiska test/produkcja z osobnymi adresami i poświadczeniami; można dodać usługę bez importu.
- Ręczne operacje REST obsługują parametry oraz schematy/przykłady odpowiedzi sukcesu i błędu, publikowane w opisie narzędzia MCP.

## 0.1.0 — 2026-11-22
- Import OpenAPI 3 / Swagger 2 (JSON/YAML) / WSDL (także document/literal) z wykrywaniem formatu; z tekstu, pliku albo adresu (SSRF, bez przekierowań, 2 MB).
- Operacja = metoda + ścieżka + parametry z JSON Schema (`$ref` rozwiązane, cykle przerwane) → `input_schema()` dla narzędzi MCP.
- `read_only` zgadywane (GET / nazwy get/list/find…), operacje włączane/wyłączane.
- `ServiceGateway`: test połączenia z poświadczeniem, wywołanie z audytem `service.call` i `run_id`.

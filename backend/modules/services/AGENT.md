# A07 — services (usługi zewnętrzne)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.14.0 · **Źródło:** adaptacja — xbpm `modules/integration_api`
(`catalog.py`: import, CRUD, `credential_usage`, `test_connection`; `auth.py` 1:1; pomocnicy z
`client.py`), `app/core/outbound.py` 1:1. Zmiany: brak szablonów `{{ }}` i KMD — operacja niesie
JSON Schema wejścia, bo wywołuje ją agent przez MCP (A08) z argumentami JSON.

## (a) Cel
Usługa zewnętrzna z definicji (OpenAPI/Swagger/WSDL) albo ręcznie opisana operacja REST +
poświadczenie → operacje gotowe do wywołania przez agentów.

## (b) Kontrakt
**provides**
- `ServiceGateway` (`container.services`): `call(svc_id, op_name, args, actor_type=…, actor_id=…, run_id=…)`,
  `test(svc)`, `http` (fabryka klientów z polityką SSRF)
- `OperationDef` (`input_schema()`, `read_only`, `enabled`), `ParamDef`, `import_definition`
- środowiska test/produkcja z osobnymi adresami i poświadczeniami; CRUD ręcznych operacji REST,
  w tym schematy i przykłady odpowiedzi sukcesu/błędu
- `get`, `search`, `to_dict`, `operations_of`, `credential_usage` (port A06), `ServiceCallError`
- encja `Service` (`Owned`); API — zob. `manifest.json`

**requires:** A03, A04, A06, core (outbound, errors, redaction, text) · **api_requires:** A03

## (c) Jak działa
1. Kreator: import definicji (`POST /import/preview`) albo ręczna usługa → poświadczenia → test;
   zapis importu ponownie weryfikuje definicję po stronie serwera.
2. Format wykrywany sam (`<` → WSDL; JSON/YAML z `openapi`/`swagger`). Nazwa i adres z definicji.
3. Parametry path/query/header + `body` → `input_schema()`; nagłówek `Authorization` z definicji
   pomijany (daje go poświadczenie).
4. Wywołanie: ścieżka względna (kodowana, bez `.`/`..`), poświadczenie tylko pod adres bazowy,
   polityka SSRF (loopback/link-local/metadane chmury zablokowane), limit 5 MB, bez przekierowań.
5. Każde wywołanie → audyt `service.call` (argumenty przez `redact`, `run_id`); test połączenia
   rozróżnia: działa / brak lub zły login (401/403) / błąd serwera / brak połączenia.
6. Usługi mają niezależne środowiska testowe i produkcyjne; port credential-usage uwzględnia
   poświadczenia obu środowisk. Kontrakt sukcesu/błędu jest dołączany do opisu narzędzia MCP.

8. MOCK (`settings.mock`): `call` zwraca `response_example` operacji, pomija sieć, poświadczenia i SSRF. Argumenty są walidowane jak zwykle.
7. Parametry: lista w zapytaniu `csv`/`repeat`, wartość stała (`fixed`), kontrola argumentów względem schematu.
   Szablony (`templates.py`): Open-Meteo i restful-api.dev dodawane jednym kliknięciem.

9. **Usługa brokera** (`format` `kafka`/`rabbitmq`, `brokers.py`): operacje publikacji (`protocol` `kafka`/`amqp`) wysyłają
   argument `body` jako JSON do tematu albo exchange i czekają na potwierdzenie brokera. Klucz z argumentu `key` albo
   pola `broker.key_field`. TLS i SASL jak u słuchaczy A19 (wspólne `kafka_security_options`), poświadczenie A06
   rozwiązywane w pamięci. Adres brokera ustawia człowiek, więc polityka SSRF go nie dotyczy (jak u słuchaczy A19).

10. **Skutki.** `OperationDef.effect_class` mówi, czy zapis da się cofnąć (domyślnie `unknown`). Tuż przed wysłaniem operacji
   zapisu z przebiegu `ServiceGateway` zgłasza zamiar (`EffectCall`) do portu `effects` (A41), a po odpowiedzi wynik
   (`EffectResult`). Błąd dziennika zostaje w logu. `hold_minutes` operacji nieodwracalnej odkłada wywołanie z przebiegu do
   poczekalni (port `waiting`), a wynik ma wtedy pole `held`. Odcisk adresu, poświadczenia i operacji pilnuje, żeby po
   zmianie w czasie czekania nic nie wyszło.

11. **Ślady odczytu** (`trace.py`, port `TraceStore`, implementacja A44). `OperationDef.fresh_seconds` (0 = wyłączone) włącza je dla
   operacji `read_only`. Agent woła wtedy `ServiceGateway.read`, pozostali (`call`: silnik, ekran, Budowniczy) zawsze pytają usługę.
   Każdy zapis przez `call` zgłasza początek i koniec, co zeruje ślady usługi. Zakres pytania zawiera definicję operacji, adres,
   `updated_at` usługi i `CredentialStore.version`. Trafienie to audyt `service.trace_hit`, bez `service.call`.
12. **Pochodzenie danych** (`control.py`). `control_args` zgaduje, które argumenty sterują narzędziem. Port `ToolWatch`
   (`gateway.watch`, A46) dostaje wywołania z etykietami. `settings.external_data` oznacza odpowiedzi usługi jako obce.
   Nic tu nie blokuje wywołania.
13. **Łączniki** (`connectors.py`, kontrakt w opisie modułu). Usługa `format="connector"` rozmawia zapytaniami przez obiekt
   z dodatku (`settings.connector` = `<dodatek>.<rodzaj>`). Platforma sprawdza adresy z `targets`, rozwiązuje poświadczenie,
   pilnuje limitów i zapisuje audyt. Treść jest sprawdzana przy zapisie i przy każdym wywołaniu, a niepewna liczy się jako zapis.
   `gateway.connection(svc, environment)` daje łącznik i połączenie modułom platformy (np. obiekty zewnętrzne).

## (d) Granice — czego moduł NIE robi
- Nie publikuje narzędzi MCP (A08) i nie decyduje, który agent może wołać operację (A10).
- Brak logowania przez operację (np. JWT z `/login` restful-api.dev), stronicowania i ograniczania rozmiaru odpowiedzi; poświadczenie: klucz w nagłówku/zapytaniu, Bearer, Basic, OAuth2.
- Brak ponowień i odświeżania definicji (ponowny import) — do dodania przy potrzebie.

## (e) Kryteria akceptacji i testy
- [x] import OpenAPI 3 (`$ref`, cykle, zmienne serwera), Swagger 2, WSDL document/literal + SOAP 1.2
- [x] czytelne błędy złych plików; XML bomb odrzucony
- [x] podgląd z adresu; przekierowanie i loopback zablokowane
- [x] wywołanie z poświadczeniem, kodowaniem ścieżki i audytem; brak/nieznane argumenty → 422
- [x] test połączenia; blokada usunięcia używanego poświadczenia
- [x] ręczna usługa REST, operacje z parametrami i przykładami/schematami sukcesu oraz błędu
- [x] osobne poświadczenia i adresy test/produkcja; aktywne środowisko jest używane przez runtime
- [x] tryb MOCK: przykład odpowiedzi zamiast wywołania API, bez poświadczeń
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/services`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.6; zasada 6; ADR-001 D6

## Przykłady MOCK
Import swaggera buduje przykłady odpowiedzi (`examples.py`), nazwane przykłady MOCK (`mock_examples`, `settings.mock_active`), wynik MOCK jest oznaczony.

**Pomoc AI przy zapytaniach** (`query_help.py`, `POST /services/{id}/assist-query`): AI dostaje instrukcję systemu (`ai_guide`
łącznika albo ustawienie `services.query_guides`, osobno dla każdego systemu), nazwy tabel i kolumn. Nigdy nie dostaje wierszy z bazy ani poświadczeń i niczego nie uruchamia. Łącznik sprawdza odpowiedź, a błąd wraca do AI raz.

**Polecenia listy tabel i kolumn** (`catalog` łącznika): administrator zmienia je dla całego systemu
(`PUT /services/connectors/{id}/catalog/{polecenie}`, prawo `settings.manage`, narzędzie `builder_set_catalog_command`).
Łącznik sprawdza treść (`check_catalog`), zapis trafia do ustawienia `services.catalog_commands` (`<system>/<polecenie>`), a
`ServiceGateway` podaje wartości każdemu połączeniu w `conn.extra["catalog"]`.

**Interfejs obiektu zewnętrznego** (`interfaces.py`, dodatek Analyst): operacje usługi REST albo SOAP przypisane do metod, których
wymaga dodatek. Leży w `Service.settings["interfaces"]`, a `to_dict` oddaje go osobno jako `interfaces` z `ready` i `problems`.
Usługa jest źródłem obiektów (`format=object_source`) dopiero z kompletem metod. Wywołania idą z `gateway.connection`, bez wpisu
`service.call`, bo zapis rekordu ma wpis w audycie obiektu. Operacja z poczekalnią nie może być metodą.

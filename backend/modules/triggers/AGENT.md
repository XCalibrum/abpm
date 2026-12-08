# A19 — triggers (usługi wyzwalające i harmonogram)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.7.0 · **Źródło:** nowy (webhook wzorowany na xbpm „web-to-process”).

## (a) Cel
Uruchamianie procesów bez człowieka: zdarzenie z zewnątrz (webhook, SOAP, Kafka, RabbitMQ) albo usługa „Harmonogram” (cron, wskazany proces i wartości jego parametrów).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A14 (procesy), A15 (silnik).

## (c) Jak działa
1. `TriggerService` publikuje zdarzenie o nazwie `event_name`; startują procesy z bloczkiem „Zdarzenie” o tej nazwie.
   Pola ładunku o kluczach zgodnych z parametrami wejściowymi procesu wypełniają je; reszta idzie do agentów jako tekst.
2. **Odporność:** zdarzenie jest najpierw zapisane (`TriggerEvent`, idempotencja po `(usługa, dedupe_key)` — nagłówek
   `Idempotency-Key`/`X-Event-Id` albo `temat:partycja:offset` z Kafki), potem przetwarzane; pętla ponawia czekające
   (backoff, najwyżej 5 prób) i nie startuje drugi raz procesu, który już wystartował (`TriggerEvent.runs`).
   Offset Kafki jest potwierdzany dopiero po zapisie zdarzenia.
3. **Harmonogram** (`kind = schedule`, bez `event_name`): `config = {cron, process_id, params}`. `ScheduleState(service_id, next_at)` w bazie,
   termin przejmuje się atomowo (`UPDATE … WHERE next_at = poprzedni`), więc dwa węzły nie uruchomią go podwójnie, zaległość po przestoju
   wykonuje się raz. Uruchomienie = `TriggerEvent` (ładunek to parametry, źródło `schedule:<termin>` albo `now:<id>` z „Uruchom teraz”),
   które `dispatch` kieruje do wskazanego procesu (opublikowana wersja). Strefa: `ABPM_SCHEDULE_TIMEZONE`. Start procesu nie ma już
   rodzaju „Harmonogram” (dawny zapis czyta się jako ręczny, migracja `0054` przeniosła terminy do usług).
4. Webhook: token w adresie, w bazie tylko skrót; token widać raz (utworzenie/rotacja); nieznany/wyłączony token → 404.
5. Autoryzacja webhooka (`config.auth.mode`): `token` (domyślny) albo `oauth_external` albo `oauth_internal` — dodatkowo wymagany `Authorization: Bearer <JWT>`
   z IdP (`oauth.py`: tylko algorytmy asymetryczne, klucz z JWKS po `kid`, odświeżanie przy nieznanym `kid`, pobieranie przez politykę SSRF).
   Odrzucenie = 401 bez powodu w odpowiedzi (powód w logu).
   Tryb `oauth_internal`: ABPM sam wydaje tokeny (`oauth_server.py`): klient (`OAuthClient`, sekret jako SHA-256) pobiera JWT ES256
   z `POST /api/oauth/token` (client credentials), `aud` = id usługi, ważny 1 h; klucze podpisujące `OAuthKey` (prywatny zaszyfrowany)
   i `GET /api/oauth/jwks`. Rotacja klucza nie unieważnia wydanych tokenów, usunięcie klienta unieważnia jego tokeny od razu.
   Adres webhooka zostaje stały, a sekretem jest token dostępu.
6. Kafka i RabbitMQ: adres serwera, TLS i CA w usłudze. Uwierzytelnienie z poświadczenia ogólnego A06 (`config.credential_id`, opcjonalne): `basic` (Kafka SASL PLAIN/SCRAM wg `sasl_mechanism`), `bearer` albo `oauth2_client_credentials` (Kafka SASL OAUTHBEARER, RabbitMQ token jako hasło). Rozwiązywane w pamięci przy starcie konsumenta. Po połączeniu temat musi istnieć, kolejka jest deklarowana pasywnie.
7. SOAP (`soap.py`): koperta 1.1/1.2 na `/api/soap/{token}` (token i autoryzacja jak webhook), zawartość operacji z `Body`
   to ładunek JSON (ten sam kształt co JSON webhooka), odpowiedź w kopercie z `eventId` albo SOAP Fault.
8. Stan słuchacza (`listener_state`, `listener_since`) zapisuje konsument w bazie, bo API może obsłużyć inny węzeł niż ten,
   który trzyma konsumenta. Start/stop = `enabled` (`POST /{id}/start|stop`), konsument reaguje w najbliższym cyklu pętli.
9. Pętla (`loop`) i konsumenci Kafki działają tylko na węźle „primary” (`app/api/internal.py`).
10. **Dziennik zdarzeń nie gubi śladu.** Każda wiadomość zostaje jako `TriggerEvent` ze statusem: `done` (przebiegi w `runs`),
    `failed` (powód w `error`, błąd danych lub procesu bez ponawiania, przejściowy do 5 prób), `unmatched` (żaden opublikowany
    proces nie czeka na zdarzenie), `rejected` (wiadomość nieprzyjęta, z powodem) albo `pending`. `failed` i `unmatched`
    można przetworzyć ponownie (`replay`), procesy już uruchomione z tego zdarzenia nie startują drugi raz.

## (d) Granice
- Kafka: bez Kerberos i mTLS (certyfikat klienta); brak natywnego CDC bazodanowego (zmiany z CDC wchodzą przez webhook/Kafka, np. Debezium).
- Limit 300 zdarzeń/min na odbiornik liczony w pamięci węzła; rozmiar ładunku do 256 KB.
- Parametry startu: stała albo `{"event": "pole.zagnieżdżone"}` z ładunku. Start bez logowania ze strony zewnętrznej to webhook (formularza zewnętrznego już nie ma).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/triggers`

## Testowe zdarzenie
`POST /trigger-services/{id}/test-event` wysyła testowe zdarzenie tą samą drogą co webhook. Do procesu trafia pełny JSON zdarzenia.

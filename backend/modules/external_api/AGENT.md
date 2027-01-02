# A35: external_api (API zewnętrzne i OAuth użytkownika)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.8.0 · **Źródło:** nowy (`todo/plugin-PLAN.md`, Etap 0).

## (a) Cel
Aplikacje poza XBPM (ośmiornica na pulpicie, rozszerzenie VS Code, dodatki poczty, komponent Salesforce) uruchamiają procesy w imieniu
zalogowanej osoby. Osoba loguje się w przeglądarce, widzi ekran zgody i może później odebrać dostęp.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A05 `settings`, A14 `processes`, A15 `engine`
(`visibility`, `detail`), A17 `artifacts` (`file_path`), A16 `human` (`list_tasks`, `can_decide`, `run_names`), A19 `triggers` (`sign_jwt`, `verify_jwt`, `AuthRejected`), A22 `objects`, A25 `files`, core.

## (c) Jak działa
1. Proces ma w specyfikacji `channels` („Dostępny w”: `desktop`, `mail`, `salesforce`), z parametrem na tekst,
   mapowaniem poczty i opcją „Pokaż wynik od razu”. Liczy się wersja opublikowana.
2. Strona zgody w UI (`/oauth/authorize`) woła `POST /api/ext/oauth/request` (co pokazać) i `/authorize` (kod).
   Nieznany klient albo obcy adres zwrotny: błąd na stronie XBPM, nigdy przekierowanie.
3. `POST /api/ext/oauth/token`: kod jednorazowy (5 min) z PKCE S256 na token dostępu (JWT ES256, 15 min) i token
   odświeżający (30 dni bezczynności, rotowany). Powtórne użycie kodu albo starego tokenu odświeżającego usuwa zgodę (wyjątek: Salesforce przez 30 s po rotacji dostaje tylko odmowę,
   bo odświeża równolegle).
4. Każde żądanie `/api/ext/v1` sprawdza: podpis, `aud`, zgodę w bazie, aktywne konto, odcisk hasła, zakres.
   Uprawnienia osoby liczy `principal_for` przy każdym żądaniu (jak sesja), widoczność procesów i przebiegów
   te same funkcje co UI (`processes.get_for`, `engine.visibility`).
5. Zadania: `GET /v1/tasks` (`tasks.read`) zwraca otwarte zadania, które osoba rozstrzyga (te same funkcje co lista
   „Zadania”), z linkiem do zadania w XBPM. Aplikacje odpytują je (działa też przez most) i powiadamiają o nowych.
   Każde zadanie ma `kind`, `title`, `summary` (do 200 znaków zwykłego tekstu z treści) i `notify` (krok procesu
   prosi o powiadomienie systemowe). `GET /v1/tasks/events` (SSE): `ready`, `tasks` (`count`, `ids`, od drugiego
   zdarzenia `new` z nowymi zadaniami w tym samym kształcie), `ping`, `revoked`, `timeout`. Zadanie do odhaczenia
   (`kind: ack`, np. z procesu „Powiadomienie dla grupy”) zamyka `POST /v1/tasks/{id}/decision` z `{"decision": "approve"}`
   (odrzucenie 422). Osobne zadanie przydzielone innej osobie (`assignees.only` z jedną osobą) nie trafia do aplikacji
   administratora.
5a. Pulpit, funkcje włączane przez administratora (`external_api.desktop.tasks`, `.files`, domyślnie wyłączone,
   `GET /me` zwraca `features`): `GET /v1/tasks/{id}` oddaje treść w Markdown (tabele, linki, obrazy, dane podglądu
   jako tabela, `/api/files/ID` przepisane na `/api/ext/v1/files/ID`), `POST /v1/tasks/{id}/decision` (`tasks.decide`)
   woła `human.complete` jak UI i budzi `task_listeners`. Wprost w aplikacji `approval`, `question`, `review`, reszta
   409 „otwórz w XBPM”. `GET /v1/files/{id}` tylko dla plików z treści zadania widocznego dla osoby albo własnych.
   `POST /v1/files` (`files.write`) zapisuje plik (A25, autor = osoba), `StartIn.files` dołącza własne pliki do przebiegu
   (`Engine.start(files=)`, stan `files`), a silnik kopiuje je do `attachments/` katalogu roboczego agenta i dopisuje
   do promptu ścieżki (agent bez „Odczyt plików” dostaje tylko informację).
   `POST /v1/tasks/{id}/claim` (opcjonalnie `take_from`) i `DELETE` (`tasks.decide`, ta sama funkcja): przyjęcie jak w UI
   (`human.claims`), ponowne przyjęcie przedłuża, odpowiedź zwraca `{id, claim}`. `POST ./claim/renew` przedłuża bez brania (po „Oddaj” nic nie
   robi). Szczegóły mają też `shared`, a 409 ma komunikat w języku z `Accept-Language` (`api.task_error`). Pole `claim` jest w liście, szczegółach
   i nowych zadaniach strumienia. Sama zmiana przyjęcia nie wysyła zdarzenia `tasks`, aplikacja widzi ją przy odpytaniu.
5b. Pulpit, rozmowy z agentami (`agent_chat.py`, zakres `agents.chat`, `features.agents`): działa, gdy administrator
   włączył `external_api.desktop.agents`, agent ma „Dostępny w aplikacji desktop” (`spec.desktop`, dziedziczone jak
   inne pola), a osoba widzi go w XBPM (`agents.get_for`) i ma `agent.run`. Inaczej 404 (brak prawa 403).
   `GET /v1/agents` (`q` w nazwie, roli i opisie, `offset`, `limit`, `total`, `folder` = nazwa folderu osoby),
   `POST /v1/agents/{id}/conversations`, `GET /v1/conversations` (historia: `agent_id`, `q`, `favorite`, `tag`, strony),
   `GET/PATCH/DELETE /v1/conversations/{id}` (wiadomości `text`, `answer` w Markdown, `status`, `attachments`,
   `active_run_id`, `can_attach`, gwiazdka, tagi), `POST .../messages` (`text`, `files` z `POST /v1/files` kopiowane
   jako załączniki rozmowy przez `chat.add_attachment`, wymaga funkcji plików), `POST .../cancel`,
   `GET .../messages/{run}/events` (SSE z `RunManager.stream`: `ready`, `text`, `tool`, `done` z całą wiadomością,
   `revoked`). Wszystko przez moduł `chat` (ta sama rozmowa widoczna w czacie XBPM, ta sama sesja CLI, limity,
   audyt `chat.message`), dodatkowo audyt `ext.chat_start`, `ext.chat_message`, `ext.chat_cancel`, a zużycie AI ma
   źródło `desktop`. Rozmowy ze stron i asystenta zadania zostają w XBPM.
5c. Dodatki (`addon_api.py`): `GET/POST /v1/addons/{id}/...` dla dodatków z `clients.ADDON_ACCESS` (dziś Pilot: zakres
   `pilots.use`, uprawnienie `remote.view`, kanały desktop i mobile, oraz Tester: zakres
   `tester.control`, uprawnienie `tester.run`, kanał desktop). `features.pilot` i `features.tester` w `/me`. Trasę daje
   `router.client_api` dodatku, a reguły kanału („Dostępny w”, przełączniki) egzekwuje `Host` (`modules/addons/client.py`).
   Kształt odpowiedzi Pilota: README dodatku `xbpm-pilot`.
5d. API danych (`data_api.py`, `data_router.py`, `data_clients.py`): rekordy obiektów z włączonym API
   (`ObjectDef.api_enabled`, karta „API” obiektu) i opublikowaną definicją. Czyta klient API (client credentials na
   `/api/ext/oauth/token`, Basic albo `client_id`+`client_secret`, token 1 h z `aud` `xbpm-data`, tylko wybrane
   obiekty) albo osoba przez aplikację z zakresem `data.read` i prawem `record.view`. Pola poufne zamaskowane, bez
   filtrowania i sortowania po nich, pola usunięte nie wychodzą. Każdy odczyt jest w historii dostępu rekordu
   (`actor_type` `api`). Limit 600 żądań na minutę. Wymiana sekretu i usunięcie klienta odcinają tokeny od razu.
5e. VS Code i wyniki przebiegu: klient `xbpm-vscode` działa jak pulpit (kanał `desktop`, loopback, te same
   przełączniki i funkcje), różni się nazwą na ekranie zgody i w „Połączonych aplikacjach”. `GET /v1/runs/{id}` ma
   `steps` (`id`, `title`, `kind`, `status`, `agent`, `branch`, `voided`, `output` i `note` bez sekretów do 4000 znaków,
   `started_at`, `finished_at`, `duration_ms`, `files`) razem z gałęziami równoległymi, a `artifacts` mają `id` (linki
   też `url`). `GET /v1/runs/{id}/artifacts/{artifact_id}` (`runs.read`, także przez most) oddaje plik tego przebiegu
   jako załącznik `application/octet-stream`. Widoczność jak przebiegu (`engine.visibility`), cudzy to 404.
6. Start: `Engine.start` ze źródłem `app` (etykieta = nazwa aplikacji), audyt `ext.run_start`.
7. Ustawienia: `external_api.enabled` (domyślnie wyłączone, wtedy trasy zwracają 404), `.bridge`, `.web_url`,
   `.cors_origins`, `.redirects.<klient>`.

## (d) Granice
- Nie ma własnej logiki widoczności ani uprawnień. Tokeny w imieniu osoby tylko za jej zgodą. Client credentials mają wyłącznie klienci API danych (tylko odczyt rekordów).
- SSE nie działa przez most (most buforuje odpowiedź): aplikacje z chmury odpytują `GET /runs/{id}`.
- Rekordy obiektów tylko do odczytu, z polami poufnymi zamaskowanymi, i tylko z obiektów z włączonym API.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/external_api tests/test_security_ext_api.py`

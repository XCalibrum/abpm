# CHANGELOG A35 external_api

## 0.12.0 (2027-01-02)
- Dodatek Tester w API aplikacji na pulpicie: zakres `tester.control`, uprawnienie `tester.run`, `features.tester` w `/me`. Aplikacja prosi o ten zakres dopiero, gdy osoba włączy Kontrolę.

## 0.11.0 (2026-12-30)
- `GET /me` zwraca `look` (styl graficzny), żeby aplikacje pokazały tę samą maskotkę co XBPM.

## 0.10.0 (2026-12-28)
- `GET /v1/runs/{id}/knowledge` (`runs.read`): dokumenty wiedzy przeczytane w przebiegu i powiązania wyniku, tylko widoczne dla osoby. Trasa jest też w moście (wymaga wydania mostu).

## 0.9.0 (2026-12-28)
- Klient `xbpm-vscode` („XBPM w VS Code”): logowanie z loopback jak pulpit, kanał `desktop`, więc procesy nie mają nowego przełącznika „Dostępny w”.
- `GET /v1/runs/{id}` (i zdarzenie `done` strumienia) ma listę kroków `steps`, razem z gałęziami równoległymi. Pozycje `artifacts` mają `id`, linki też `url`, a lista obejmuje pliki z gałęzi.
- `GET /v1/runs/{id}/artifacts/{artifact_id}` (`runs.read`): pobranie pliku wyniku, tylko dla przebiegu widocznego dla osoby. Trasa jest też w moście (wymaga wydania mostu). Wszystko zgodne wstecz.

## 0.8.0 — 2026-12-28
- API danych: `GET /v1/objects`, `.../records` (filtry, sortowanie, strony, `updated_after`), `.../records/{id}`, `GET /v1/data/openapi.json` z typami pól. Klienci API (`/api/ext/api-clients`, `grant_type=client_credentials`) z wybranymi obiektami. Także przez most. Zmiana zachowania: rekordy czyta się tylko z obiektów z włączonym API (również token `data.read` aplikacji).

## 0.7.0 — 2026-12-27
- Pilot w aplikacjach: nowy zakres `pilots.use` i flaga `features.pilot` (dodatek zainstalowany, włączony, z trasami dla aplikacji, osoba ma `remote.view`). Trasy dodatku pod `/v1/addons/pilot/...` (platforma sprawdza token, zakres i uprawnienie), żądania zmieniające w audycie jako `ext.addon_call`.
- Procesy i agenci uruchamiani z pilota w aplikacji podlegają tym samym regułom co pozostałe trasy: „Dostępny w” i przełączniki administratora.

## 0.6.0 — 2026-12-27
- Zadania z punktu kontrolnego w `/v1/tasks`: decyzja w treści zadania, `GET /v1/tasks/{id}` ma pole `corrections`. Zgodne wstecz: `approve` przyjmuje wszystko, `reject` z powodem odrzuca proces.

## 0.5.1 — 2026-12-27
- Ostatnie przebiegi nie wczytują stanu, danych wejściowych ani definicji procesu.

## 0.5.0 — 2026-12-26
- `POST /v1/tasks/{id}/claim/renew` (`tasks.decide`): przedłuża przyjęcie tylko temu, kto je nadal ma, więc po „Oddaj” nie bierze zadania ponownie. Trasa jest też w moście.
- `GET /v1/tasks/{id}`: pole `shared` (zadanie może rozstrzygnąć więcej niż jedna osoba), jak w UI.
- 409 `human.claimed` i `human.closed` z `claim` i `decision`: komunikat po angielsku przy `Accept-Language: en`, inaczej po polsku, bez odsyłania do XBPM. Kody i statusy bez zmian, wszystko dodane zgodnie wstecz.

## 0.4.0 — 2026-12-26
- `GET /v1/tasks`: opcjonalne `q`, `limit`, `offset` i pole `total`. Poprawka: zadania osoby nie znikają za cudzymi nowszymi.

## 0.3.0 — 2026-12-26
- `GET /v1/effects?state=waiting` (`runs.read`) i `POST /v1/effects/{id}/stop` (`tasks.decide`): poczekalnia skutków w aplikacjach, pod przełącznikiem zadań.
- `POST` i `DELETE /api/ext/v1/tasks/{id}/claim` („Biorę to”, „Oddaj”, przejęcie z `take_from`), zakres `tasks.decide`, funkcja „zadania w aplikacji”, audyt `ext.task_claim` i `ext.task_release`.
- Lista, szczegóły i nowe zadania ze strumienia mają pole `claim` (`user_id`, `name`, `since`, `mine` albo `null`). Trasa jest też w moście. Tylko dodane pola i adresy.

## 0.2.3 — 2026-12-26
- Start z wiadomością z poczty oznacza dane jako obce, start bez niej jako zaufane (etykiety pochodzenia, A46).
- Bliźniak (A43): wysyłka powiadomienia push w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.
- Lista ostatnich przebiegów pomija przebiegi próbne.

## 0.2.2 — 2026-12-24
- Równoległe odświeżenie tokenu przez Salesforce nie odbiera już zgody (okno 30 s, bez wydawania tokenów).

## 0.2.1 — 2026-12-24
- CORS także dla metadanych OAuth (`/.well-known/oauth-authorization-server`), bez tego panel Outlooka z innego źródła nie zaczynał logowania.

## Niewydane
- XBPM Desktop (PWA) przez most: przełącznik `external_api.desktop.web_bridge` (domyślnie wyłączony, wymaga mostu, API dla mostu i kanału pulpitu). Gdy włączony, adres mostu (`/desktop/`) jest dozwolonym adresem zwrotnym klienta `xbpm-desktop-web`, a `GET /api/bridge/ext/desktop-web` (204 albo 404) mówi mostowi, czy ma serwować stronę. Ekran logowania i zgody zostaje w XBPM. Most przekazuje też strumienie `.../events` na bieżąco (zmiana w `bridge/`, zdanie „Przez most nie działa” w opisie `GET /v1/tasks/events` już nie obowiązuje).
- Aplikacja na telefon (XBPM Mobile): klient `xbpm-mobile` ze stałym adresem zwrotnym `pl.calibrum.xbpm:/oauth` (RFC 8252 §7.1), kanał procesu `mobile` (przełącznik `external_api.channels.mobile`), funkcje `external_api.mobile.tasks|files|agents|push` (`features` w `GET /v1/me`, telefon ma też `push`), agent `spec.mobile`, zużycie AI ze źródłem `mobile`. Powiadomienia push przez Expo: `PUT /v1/push` (token, platforma, język), `DELETE /v1/push`, tabele `ext_push_devices` i `ext_push_watches` (migracja `0102`, usunięcie zgody usuwa urządzenie), pętla `push_loop` co 20 s na węźle pracy w tle: nowe zadania z `notify` (zakres `tasks.read` i funkcja zadań) i koniec przebiegów uruchomionych z telefonu, tokeny `DeviceNotRegistered` usuwane. Ekran zgody pokazuje schemat zamiast hosta dla adresu bez hosta.
- Rozmowy z agentami w aplikacji na pulpicie (`agent_chat.py`, zakres `agents.chat`, przełącznik `external_api.desktop.agents`, `features.agents` w `GET /v1/me`): `GET /v1/agents`, `POST /v1/agents/{id}/conversations`, `GET /v1/conversations`, `GET/PATCH/DELETE /v1/conversations/{id}`, `POST .../messages` (z plikami z `POST /v1/files`), `POST .../cancel`, `GET .../messages/{run}/events` (SSE). Przez moduł `chat`, zużycie AI ze źródłem `desktop`.
- Powiadomienia: `GET /v1/tasks` i `GET /v1/tasks/{id}` zwracają `summary` (krótka treść bez Markdown) i `notify`, strumień `GET /v1/tasks/events` od drugiego zdarzenia `tasks` dodaje `new` (nowe zadania z tymi polami). Zadanie do odhaczenia (`kind: ack`) zamyka się w aplikacji `{"decision": "approve"}`. Osobne zadanie innej osoby nie trafia do aplikacji administratora.
- Zadania asystenta napraw (`repair`, `repair_process`) rozstrzygane w aplikacji: `GET /v1/tasks/{id}` zwraca `modes` i `repair`, zmiany procesu dopisane do treści; `POST .../decision` przyjmuje `values.mode`.
- Zadania manualne i podglądy z formularzem wypełniane w aplikacji: `GET /v1/tasks/{id}` zwraca `form` (pola, wartości wstępne,
  co wolno zmienić), `POST /v1/tasks/{id}/decision` przyjmuje `values` (tabela = numery wierszy). Formularz z polem „rekord”
  albo „obiekt” zostaje w XBPM (`inline: false`).
- `GET /v1/tasks/events` (SSE, `tasks.read`): `ready`, `tasks` przy każdej zmianie zbioru otwartych zadań (sprawdzanie co 3 s),
  `ping`. Aplikacja pyta wtedy o listę, więc powiadomienie przychodzi po kilku sekundach. Przez most nie działa.
- `GET /v1/me` zwraca `season` (ustawienie systemowe `ui.season`): aplikacje pokazują te same dodatki sezonowe co XBPM.
- Pulpit: zadania w aplikacji i pliki w poleceniu (włącza administrator, `external_api.desktop.tasks` i `.files`).
  `GET /v1/tasks/{id}`, `POST /v1/tasks/{id}/decision`, `GET /v1/files/{id}`, `POST /v1/files`, pole `files` w `POST /v1/runs`,
  `features` w `GET /v1/me`, zakresy `tasks.decide` i `files.write`. Silnik (A15) kopiuje pliki przebiegu do `attachments/`
  katalogu roboczego agenta.
- `state` do 2048 znaków (Auth Provider Salesforce wysyła ok. 800, wcześniej zgoda kończyła się błędem 422).
- `GET /api/ext/v1/tasks` (nowy zakres `tasks.read`, także przez most): otwarte zadania, które osoba rozstrzyga,
  z linkiem `…/tasks?task=<id>`. Aplikacja na pulpicie odpytuje je i powiadamia o nowych.
- Globalne przełączniki integracji kanałów (`external_api.channels.desktop|mail|salesforce`, Ustawienia → System → „Aplikacje
  zewnętrzne”): wyłączony kanał wycina procesy z listy `/api/ext/v1/processes` i blokuje start (404).

## 0.1.1 (2026-12-18)
- Kod autoryzacji i token odświeżający zużywane warunkowym zapisem: z dwóch równoczesnych wymian (dwa węzły,
  PostgreSQL, także SQLite) tokeny dostaje jedna, przy kodzie zgoda wydana nim przepada.
- Otwarty strumień SSE kończy się zdarzeniem `revoked` po odebraniu dostępu, zmianie hasła albo wyłączeniu konta.

## 0.1.0 (2026-12-18)
- Nowy moduł (migracja `0089`, tabele `ext_auth_codes`, `ext_grants`): OAuth 2.0 Authorization Code + PKCE dla
  aplikacji zewnętrznych, API `/api/ext/v1`, „Połączone aplikacje”, CORS z listy, trasy przez most.

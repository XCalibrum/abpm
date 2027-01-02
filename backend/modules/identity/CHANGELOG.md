# CHANGELOG — A03 identity

## 0.23.0 (2027-01-02)
- Uprawnienie `tester.machines` (dodatek Tester, grupa Administracja): dopuszczanie komputerów, na których testy klikają same. Domyślnie tylko administrator.

## 0.22.0 (2027-01-02)
- Uprawnienia `tester.view`, `tester.manage` i `tester.run` (dodatek Tester, grupa Praca). Domyślnie tworzy i wykonuje autor procesów.

## 0.21.1 (2027-01-01)
- W przerwie na przenoszenie bazy odczyt nie przedłuża sesji zapisem.

## 0.21.0 (2026-12-31)
- `PATCH /api/users/{id}` przyjmuje `sync_role`: true przywraca uprawnienia z roli, false zapisuje je na koncie do ręcznej edycji.

## 0.20.0 (2026-12-31)
- Uprawnienia `talker.view` i `talker.manage` (dodatek Talker). Domyślnie zarządzanie ma autor procesów.

## 0.19.0 (2026-12-30)
- Uprawnienie `guest.manage` (katalog gości, grupy, ważność kodów): konfigurator i autor procesów.

## 0.18.0 (2026-12-30)
- Link wysyłany przy zakładaniu konta idzie szablonem `welcome`. „Wyślij link” i „Nie pamiętam hasła” zostają przy `password`.

## 0.17.0 — 2026-12-29
- Link do hasła w nowym wyglądzie wiadomości; `POST /auth/forgot` przyjmuje `locale` ekranu logowania, link od administratora idzie w języku głównym.
- `/api/auth/mail/design` (odczyt i zapis), `/preview` i `/test`, tylko `user.manage`.

## Niewydane
- Uprawnienia `remote.view` i `remote.manage` dla dodatku Pilot: podgląd mają role uruchamiające, tworzenie autorzy procesów i agentów oraz konfigurator.

## 0.16.0 — 2026-12-26
- `GET /api/users` oddaje stronę (`q`, `letter`, `limit` do 200, `offset`) z `total` i `letters`. Wcześniej wszystkie konta naraz.

## 0.15.2 — 2026-12-26
- `hold_minutes` w `PUT /api/auth/mail`.

## 0.15.1 — 2026-12-26
- Bliźniak (A43): połączenie LDAP w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.

## Niewydane
- Uprawnienia `library.view` i `library.manage` (role robocze), folder `library`, `folders.split_path`, `folders.find_path` i `folders.ensure_path` („A/B/C” z tworzeniem brakujących folderów).
- Cudze konto z uprawnieniami wykraczającymi poza uprawnienia zarządzającego jest dla niego tylko do podglądu (hasło, link, e-mail, stan, role, uprawnienia, odblokowanie): wcześniej `user.manage` wystarczało do przejęcia konta administratora.
- Role jako encje (`roles.py`, tabela `roles`, migracja 0106): własne role, zmiana i usuwanie wbudowanych (poza administratorem, wykonawcy nie można usunąć), przywracanie domyślnych. API `GET/POST /api/roles`, `GET/PATCH/DELETE /api/roles/{key}`, `GET /api/role-options` (szukanie i strony). Nikt nie nada przez rolę ani przełącznik uprawnienia, którego sam nie ma. Rola nowych kont domenowych nie może mieć uprawnień administracyjnych.
- Podgląd osobno od zmian: nowe uprawnienia `skill.view`, `service.view`, `mcp.view`, `credential.view`, `object.view`, `trigger.view`/`trigger.manage`, `sharing.view`/`sharing.manage`, `usage.view` (Wykorzystanie AI, dotąd `settings.manage`) oraz `record.view`/`record.manage` (rekordy obiektów, dotąd w `object.manage`). `Principal.can("x.view")` zachodzi też przy `x.manage`. Migracja 0103 nadaje nowe uprawnienia kontom z ręcznym zestawem, żeby nic im nie ubyło.
- `groups.resolve_people` (pomieszane id osób i grup z danych przebiegu → istniejące osoby i grupy) i `groups.member_ids` (aktywni członkowie grup).
- Sesja wygasa po `session_idle_minutes` (domyślnie 120) bez użycia, użycie przesuwa termin, najdalej do `session_hours` od logowania.
- `POST /api/auth/login` zwraca token tylko z `bearer: true` (klient API), przeglądarce wystarcza ciasteczko HttpOnly. Losowe hasło pierwszego administratora jest tymczasowe, zmiana hasła konta `admin` usuwa plik z hasłem. Wyszukiwanie po fragmencie i tagach bez symboli wieloznacznych LIKE.
- Blokada logowania na parę login i adres (`login_max_failures`), konto blokuje się dopiero po dziesięciokrotności z wielu adresów. Nieistniejące konto dostaje te same odpowiedzi (429). Odblokowanie czyści też licznik w pamięci.
- `access.ensure_bindable`: poświadczenie podpina (wysyła pod adres elementu) tylko jego właściciel albo administrator, widoczność nie wystarcza.
- Uprawnienie `agent.shell` (powłoka w skillach agentów, grupa „admin”).
- Uprawnienia `server.execute` (serwery MCP stdio, ścieżki CLI, aktualizacja aplikacji), `server.files` (katalogi serwera w źródłach wiedzy) i `security.keys` (klucz podpisu tokenów OAuth), grupa „admin”.

## 0.15.0 — 2026-12-24
- Widoczność folderów (domyślnie publiczne, migracja `0108`), udostępnianie osobom i grupom, `Principal.hidden_ids`: prywatny folder ukrywa też publiczne elementy w środku.

## 0.13.0 (2026-12-14)
- Uprawnienie `form.use` (Formularze). `POST /api/users/{id}/password`: hasło nadane przez administratora. Po zalogowaniu hasłem nadanym albo tymczasowym wymagana jest zmiana (403 `auth.password_change_required`). Migracja `0075`.

## 0.12.0 — 2026-12-14
- Drzewo folderów `forms`, `Shared` w publicznym API modułu.

## 0.11.0 (2026-12-13)
- Limit nieudanych logowań z jednego adresu IP (50 w 10 min, potem 429) obok blokady konta.
- `ABPM_ENV=prod` zawsze z logowaniem (`ABPM_AUTH_ENABLED=false` w produkcji zatrzymuje start). Pierwsze uruchomienie z logowaniem: konto `admin` dostaje hasło z `ABPM_ADMIN_PASSWORD` albo losowe w pliku `<data_dir>/initial-admin-password.txt` (`app/first_admin.py`).
- Ochrona przed CSRF dla sesji w ciasteczku: żądanie zmieniające dane z ciasteczkiem i bez `Authorization` musi mieć `Sec-Fetch-Site: same-origin` albo własny `Origin` (`app/core/csrf.py`, 403 `csrf.rejected`).

## 0.10.0 (2026-12-08)
- `/api/auth/mail`: `credential_id` zamiast hasła (wskazanie wymaga `credential.manage` i widoczności poświadczenia), odpowiedź podaje nazwę i rodzaj poświadczenia.

## 0.9.0 (2026-12-08)
- E-mail konta jako drugi login (`users.email`, unikalny). Konto można założyć z samym adresem. Migracja `0067`.
- Link do ustawienia hasła: jednorazowy, w bazie tylko HMAC, 24 godz. (od administratora) albo 1 godz. (z ekranu logowania), unieważniany po zmianie hasła, adresu i po wyłączeniu konta. Publiczne trasy z limitem na IP, `POST /api/auth/forgot` nie zdradza, czy konto istnieje (domyślnie wyłączone).
- „Tylko logowanie domenowe” na koncie (`domain_only`): usuwa hasło, kończy sesje, a przy pierwszym logowaniu domenowym łączy konto po loginie lub adresie. Nie da się na własnym koncie ani na ostatnim administratorze z hasłem.
- Konfiguracja poczty `GET/PUT /api/auth/mail` (moduł `mail`, tylko `user.manage`). Test dostawcy tożsamości przyjmuje `?kind=`.
- Bez narzędzi Budowniczego, tak jak całe zarządzanie kontami.

## 0.8.0 (2026-12-08)
- Logowanie domenowe: LDAP / Active Directory (własny klient, tylko po TLS) albo OpenID Connect (grant hasłowy). Konfiguracja `GET/PUT /api/auth/provider`, `POST /api/auth/provider/test` (`user.manage`). Migracja `0062`.
- Konto JIT przy pierwszym udanym logowaniu (`POST /api/auth/login` z `domain: true`), z rolą domyślną inną niż administrator. Wiązane po identyfikatorze z IdP, konto lokalne o tym samym loginie zostaje osobne. Konto domenowe nie ma hasła w XBPM.
- `GET /api/auth/status` podaje nazwę domeny, `GET /api/me` i API użytkowników pole `source`. Audyt `user.provision`, `identity_provider.update`.
- Bez narzędzi Budowniczego, tak jak całe zarządzanie kontami: agent nie może zmieniać miejsca, do którego trafiają hasła.

## 0.7.0 (2026-12-08)
- Usługi zewnętrzne, poświadczenia, serwery MCP i usługi wyzwalające mają widoczność (domieszka `Shared`): nowe są prywatne, publiczne widzą i używają wszyscy, zmienia właściciel albo administrator. Migracja `0061` zostawia istniejące wpisy publiczne.
- `resource_guard` (strażnik tras routera), `access.ensure_usable` (przy zapisie wolno wskazać tylko widoczny zasób), `ResourceMeta`.
- Wskazania zapisane w konfiguracji działają przy uruchomieniu także dla innych osób. Prywatna usługa wyzwalająca (poza harmonogramem) uruchamia tylko procesy właściciela. Narzędzie `builder_set_visibility`.

## 0.6.0 — 2026-11-24
- Domieszka `Audited` (`created_by`, `updated_by`, `updated_at`), stemplowanie w jednym miejscu (`before_flush`), `audited_route` dokłada twórcę i edytującego do odpowiedzi API (migracja `0038`). Uprawnienie `process.publish` w roli autora procesów.

## 0.5.0 — 2026-11-24
- Usunięcie folderu przenosi podfoldery i zasoby piętro wyżej (folder nadrzędny albo katalog główny), nic nie ginie; kolizja nazwy podfolderu w miejscu docelowym = 409 `folders.name_taken`. Dotąd niepusty folder nie dawał się usunąć.

## 0.4.0 — 2026-11-24
- Logowanie (wersja nieprodukcyjna): hasła Argon2id, sesje (w bazie tylko HMAC tokenu; Bearer albo ciasteczko `abpm_session`), blokada po błędnych próbach, zmiana i reset hasła. `ABPM_AUTH_ENABLED=false` (domyślnie) zostawia stub „admin”.
- Uprawnienia na koncie: `User.custom_permissions` + `UserPermission`; szablony ról (nowe: agent_author, configurator, auditor) nakłada administrator, a potem może włączać i wyłączać pojedyncze uprawnienia. Zmiana kończy sesje użytkownika. Ostatni aktywny administrator chroniony (409 `identity.last_admin`).
- API użytkowników: PATCH, unlock, reset-password, `GET /roles`, `GET /permissions`; audyt `user.*` (bez haseł). Migracja `0031`.
- Seed deweloperski `app/seed_dev.py` z `.secret/logowanie.md`; `scripts/dev.mjs` włącza logowanie, gdy plik istnieje.

## 0.3.0 — 2026-11-24
- Foldery: `PUT /folders/{id}` zmienia nazwę i/albo przenosi folder (`parent_id`, `to_root`) z walidacją cyklu, głębokości i kolizji nazw.

## 0.2.0 — 2026-11-24
- Role (executor, skill_author, process_author, administrator) → uprawnienia po stronie serwera; `GET /me/permissions`, `/users` (administrator); stub „admin” ma rolę administratora (migracja 0021).
- Własność i widoczność (`private`/`public`): `Classified` (visibility, folder_id, tags) dla procesów i agentów, foldery (`/folders`), `PATCH …/meta`, filtry listy (scope, folder, tag, q), publiczne zasoby tylko do odczytu/uruchomienia, kopia = nowy właściciel (migracja 0022). Publikacja procesu wymaga publicznych agentów i podprocesów.

## 0.1.1 — 2026-11-22
- `Permission.SETTINGS_MANAGE` (A05), `Permission.CREDENTIAL_MANAGE` (A06), `Permission.SERVICE_MANAGE` (A07), `Permission.MCP_MANAGE` (A08), `Permission.AGENT_MANAGE` (A10), `Permission.AGENT_RUN` (A09).

## 0.1.0 — 2026-11-22
- Stub `current_user` („admin”, wszystkie uprawnienia), `require`, `Principal`, `Permission`.
- Encja `User`, domieszka `Owned` (`owner_id`), `GET /api/me`.

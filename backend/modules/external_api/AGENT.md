# A35: external_api (API zewnętrzne i OAuth użytkownika)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (`todo/plugin-PLAN.md`, Etap 0).

## (a) Cel
Aplikacje poza XBPM (ośmiornica na pulpicie, dodatki poczty, komponent Salesforce) uruchamiają procesy w imieniu
zalogowanej osoby. Osoba loguje się w przeglądarce, widzi ekran zgody i może później odebrać dostęp.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A05 `settings`, A14 `processes`, A15 `engine`
(`visibility`, `detail`), A16 `human` (`list_tasks`, `can_decide`, `run_names`), A19 `triggers` (`sign_jwt`, `verify_jwt`, `AuthRejected`), A22 `objects`, core.

## (c) Jak działa
1. Proces ma w specyfikacji `channels` („Dostępny w”: `desktop`, `mail`, `salesforce`), z parametrem na tekst,
   mapowaniem poczty i opcją „Pokaż wynik od razu”. Liczy się wersja opublikowana.
2. Strona zgody w UI (`/oauth/authorize`) woła `POST /api/ext/oauth/request` (co pokazać) i `/authorize` (kod).
   Nieznany klient albo obcy adres zwrotny: błąd na stronie XBPM, nigdy przekierowanie.
3. `POST /api/ext/oauth/token`: kod jednorazowy (5 min) z PKCE S256 na token dostępu (JWT ES256, 15 min) i token
   odświeżający (30 dni bezczynności, rotowany). Powtórne użycie kodu albo starego tokenu odświeżającego usuwa zgodę.
4. Każde żądanie `/api/ext/v1` sprawdza: podpis, `aud`, zgodę w bazie, aktywne konto, odcisk hasła, zakres.
   Uprawnienia osoby liczy `principal_for` przy każdym żądaniu (jak sesja), widoczność procesów i przebiegów
   te same funkcje co UI (`processes.get_for`, `engine.visibility`).
5. Zadania: `GET /v1/tasks` (`tasks.read`) zwraca otwarte zadania, które osoba rozstrzyga (te same funkcje co lista
   „Zadania”), z linkiem do zadania w XBPM. Aplikacje odpytują je (działa też przez most) i powiadamiają o nowych.
6. Start: `Engine.start` ze źródłem `app` (etykieta = nazwa aplikacji), audyt `ext.run_start`.
7. Ustawienia: `external_api.enabled` (domyślnie wyłączone, wtedy trasy zwracają 404), `.bridge`, `.web_url`,
   `.cors_origins`, `.redirects.<klient>`.

## (d) Granice
- Nie ma własnej logiki widoczności ani uprawnień. Nie wydaje tokenów bez zgody osoby (brak client credentials).
- SSE nie działa przez most (most buforuje odpowiedź): aplikacje z chmury odpytują `GET /runs/{id}`.
- Rekordy obiektów tylko do odczytu, z polami poufnymi zamaskowanymi.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/external_api tests/test_security_ext_api.py`

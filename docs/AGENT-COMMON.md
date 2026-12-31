# AGENT-COMMON — wspólne ustalenia dla agentów

Jedno miejsce reguł powtarzalnych. Karty modułów (`AGENT.md`) tylko się tu odwołują.
Źródła: `PLAN-REALIZACJI.md`, [`ARCHITECTURE.md`](ARCHITECTURE.md)
(ADR-001, mapa modułów), kod referencyjny `../xbpm`. Wzór: xbpm `docs/AGENT-COMMON.md`.

## 1. Praca nad modułem

1. Jedno zadanie = jeden moduł. Czytasz: kartę `AGENT.md` modułu, sekcje *provides* modułów
   z *requires*, ten plik, a przy przenoszeniu — **tylko** pliki xbpm wskazane w polu **Źródło**.
   Nie wczytujesz całego xbpm ani całego planu.
2. Zależności muszą mieć status DONE w `PROGRESS.md`.
3. Pole **Źródło** karty: `kopia` (1:1 + zmiana nazw `XPBM_`→`ABPM_`, `xpbm`→`abpm`),
   `adaptacja` (wskazane pliki + lista zmian) albo `nowy`. Kopiujemy tylko to, czego moduł
   potrzebuje — bez martwego kodu.
4. Kolejność ról: developer → tester (niezależne testy) → reviewer (bez zmian w kodzie,
   oceny techniczna / bezpieczeństwo / jakość 1–10, każda ≥ 8) → poprawki → ponowne testy.
5. Ukończenie = dowody: testy modułu i modułów zależnych zielone, `npm run lint` czysty.
6. Zmiana kontraktu (`provides`) = bump `version` w `manifest.json` + wpis w `CHANGELOG.md`.
7. Po DONE: aktualizacja `PROGRESS.md` (status, testy, oceny).
8. **Nowa funkcjonalność = Narzędzia XBPM.** Każda funkcja, którą człowiek robi w UI (nowy rodzaj zasobu, nowe pole
   specyfikacji, nowy krok procesu, nowy typ pola formularza), ma trafić też do Budowniczego (moduł `builder`, A21):
   rozszerz albo popraw narzędzia `builder_*` i `builder_get_schema`, dopisz test oraz wpis w `CHANGELOG.md` modułu `builder`.
   Bez tego agent „Architekt XBPM” nie potrafi tej funkcji użyć. Nowe narzędzie zapisu rejestruje element w rozmowie
   przewodnika (`builder/guard.py`: `CREATING` dla tworzenia, `GUARDED` dla zmiany i publikacji), a nowy rodzaj
   zasobu dostaje też narzędzie usuwania (`builder/delete.py`) i sprawdzanie zależności (`builder/dependents.py`).
   Narzędzie, które usuwa, ma `destructive=True` i `describe` (przy obcej treści decyduje człowiek, moduł `immunity`).

9. **Wersja z liczby commitów.** Numer wersji liczy się z liczby commitów (`backend/app/versions.json`, `scripts/version.mjs`):
   start 0.0.1, co 10 commitów rośnie trzecia liczba, co 100 druga, co 1000 pierwsza. Gdy commit, który robisz,
   ma numer podzielny przez 10 (`npm run version` pokazuje, czy brakuje wpisu), dopisz przed nim wpis:
   `node scripts/version.mjs stamp --pl "co się zmieniło" --en "what changed"` (opis dla użytkownika, po polsku i po
   angielsku, z całego progu 10 commitów). `npm run lint` pilnuje wpisów. Klienci aktualizują się z GitHuba
   przyciskiem w Ustawieniach (System → O programie), który porównuje ten plik z repozytorium.

## 2. Granice modułów

- Moduł importuje inne moduły **tylko przez ich `__init__.py`** (publiczne API).
  Wyjątki: `modules.<x>.deps` (zależności FastAPI) oraz `modules.<x>.router` w `app/main.py`.
  Regułę i brak cykli sprawdza `backend/tests/test_architecture.py`.
- `requires` w manifeście = zależności logiki; zależność warstwy API (np. `require` z A03
  w routerze) wpisuj w `api_requires`.
- Zależności „w górę” (np. silnik → runtime agenta) idą przez **porty** (`Protocol`)
  wstrzykiwane w `backend/app/wiring.py`.
- Encje modułu w `<moduł>/models.py`, eksportowane w `__init__`; rejestracja tabel:
  `backend/app/models.py`. Schemat bazy zmienia **tylko** migracja Alembic
  (`backend/tests/test_migrations.py` pilnuje zgodności z modelami).
- Encje biznesowe dziedziczą `modules.identity.Owned` (`owner_id`); endpointy zależą od
  `current_user` / `require(...)` (A03) — także zanim pojawi się logowanie.
- Frontend: wspólne kontrolki tylko z `modules/design_system`; widok zaawansowany tylko przez
  `AdvancedOnly` / `useAdvancedView` z `modules/shell`.

## 3. Nazewnictwo

| Element | Konwencja |
|---|---|
| moduł backend | `backend/modules/<nazwa_snake>/` |
| moduł frontend | `frontend/src/modules/<nazwa_snake>/` |
| klucze błędów / issues | `<moduł>.<przyczyna>` (np. `agents.name_taken`) |
| klucze tekstów UI | `<obszar>.<nazwa>` (np. `nav.agents`) |
| uprawnienia | `<zasób>.<akcja>` (np. `agent.edit`) — tylko `modules.identity.Permission` |
| akcje audytu | `<zasób>.<akcja>` (np. `agent.create`, `run.tool_call`) |
| zmienne środowiskowe | `ABPM_<NAZWA>` |

## 4. Błędy i komunikaty

- Backend zgłasza `DomainError` / `ValidationFailed` (`app/core/errors.py`): `code`,
  `message` (ludzki, PL), opcjonalnie `technical` (tylko dla `is_technical`) i `issues`.
- Format odpowiedzi: `{"error": {"code", "message", "issues": [...], "technical"?}}`.
- Nigdy stacktrace, nazwy klas ani surowe wyjątki (także z Claude CLI) w API i UI.
- **Styl tekstów** (UI, komunikaty, opisy narzędzi MCP, dokumentacja): bez myślnika „—” i bez średnika łączącego
  zdania. Dwa zdania rozdzielasz kropką, wtrącenie ujmujesz w przecinki albo nawias, wyjaśnienie dajesz po dwukropku.
- Komunikat mówi, **co zrobić** („Zaloguj Claude CLI na serwerze: `claude login`.”).

## 5. Sekrety i dane wrażliwe

- Wszystko, co trafia do logów, audytu, pamięci agentów i promptów, przechodzi przez
  `app.core.redaction.redact` (a od A13 także przez anonimizator).
- Sekrety tylko jako `secret_ref` (A06). API nigdy nie zwraca wartości sekretów.
- Agent dostaje poświadczenia wyłącznie pośrednio — przez narzędzia MCP XBPM (A08), nigdy w promptcie.

## 6. Testy

- Backend: `pytest` (async), fixtures w `backend/tests/fixtures.py` (`db`, `settings`,
  `container`, `client`). Testy modułu w `<moduł>/tests/`; nazwy `test_<co>_<kiedy>`.
  Idą równolegle (`pytest-xdist`, najwyżej 8 procesów), więc test nie może zależeć od kolejności ani od
  wspólnych plików i portów. Po kolei: `pytest -n 0`. Na PostgreSQL zawsze po kolei.
- Claude CLI w testach **nie jest uruchamiane** — runtime (A09) testujemy na nagranych
  strumieniach `stream-json` w `<moduł>/tests/fixtures/`.
- Frontend: Vitest + Testing Library, `src/test/utils.tsx` (`mockApi`, `renderApp`);
  zapytania po rolach/etykietach, bez selektorów CSS.
- Komendy: `npm test`, `npm run lint` (ruff, ruff format, mypy --strict, eslint, tsc)
  albo `make test` / `make lint`.

## 7. UX

- **Bez uprawnienia nie ma przycisku.** Odmowa po kliknięciu to błąd. Nowy ekran dopisuje regułę w `shell/access.ts` (`writeRequiredFor`, to samo uprawnienie co na serwerze). Wspólne kontrolki same się chowają, własne przyciski owija się w `Editing` z `design_system`.
- **Jeden układ każdego ekranu** (`design_system`): `Page` — ta sama szerokość i nagłówek o stałej
  wysokości; **akcje ekranu zawsze w prawym górnym rogu**, główna (primary) najbardziej z prawej, usuń jako
  ikona po lewej od nich. Listy = `TileGrid` (kafelki równe w wierszu, treść kafelka nigdy nie jest ucinana, przycisk „Dodaj…” w nagłówku
  także przy pustej liście), szczegóły i ustawienia = karty (`Card` w `CardGrid`), formularze = `FormPage`
  (pola w karcie; tworzenie ma w nagłówku Anuluj i „Utwórz”, edycja zapisuje się sama, punkt niżej). Akcje sekcji (np. „+”) w nagłówku karty.
- **Na każdym kafelku listy te same akcje** (`TileActions`): ołówek (podwidok edycji) i kosz (usunięcie po
  potwierdzeniu), w tej kolejności, z dostępną nazwą „Edytuj: nazwa” i „Usuń: nazwa”. Kafelek folderu różni
  się od elementu (`variant="folder"`: kreskowana ramka i tło `bg-raised`), żeby katalog był czytelny.
- **Główna akcja elementu listy** (`Tile main`): na kafelku zakładka z samą ikoną w prawym dolnym rogu, w tabeli osobna kolumna przed
  resztą akcji. Domyślnie „Edytuj” (z `TileActions`, ołówek u góry wtedy znika) albo „Otwórz” (gdy kafelek ma inne akcje). Lista z ważniejszą akcją ją podaje
  (agent: rozmowa, proces i przewodnik: uruchomienie, strona: podgląd, obiekt: dane) i nie powtarza jej wśród ikon.
- **Szczegóły edytuje się w miejscu:** pola zapisują się po zmianie/wyjściu z pola (`TextField`, przełączniki)
  — bez osobnych podwidoków dla pojedynczych ustawień.
- **Edycja bez „Zapisz”:** ekran edycji istniejącego elementu przekazuje do `FormPage` `autoSave={…}` (wszystko,
  co trafia do zapisu, `null` = jeszcze się wczytuje) albo `auto={useAutoSave(…)}`, gdy ma podwidoki. `onSubmit`
  zwraca wtedy `false` przy błędzie i nie opuszcza ekranu. Przełączniki i wybory zapisują się od razu, pole tekstowe
  po wyjściu z niego. Przycisk zostaje przy tworzeniu, przy sekretach (i tym, co musi do nich pasować) i przy
  świadomych działaniach (publikacja, wystawienie na zewnątrz). Maskotka zapisu pokazuje, że zapis się udał.
- **Definiuj raz, wybieraj wiele razy:** elementy wspólne (skille, wiedza, usługi, poświadczenia) mają własną
  zakładkę; ekrany, które z nich korzystają, tylko je wybierają (`ToggleList`).
- **Wybór z danych, które mogą urosnąć** (użytkownicy, zasoby, rekordy): zawsze okno z szukaniem i stronami
  (`PickerField` / `PickerDialog`, dla użytkowników `modalOnly`), a API oddaje strony (`q`, `ids`, `limit`, `offset`).
  Nigdy lista wszystkiego w formularzu: danych mogą być tysiące.
- **Prosto domyślnie:** ekran pokazuje minimum potrzebne do pracy; reszta w `<AdvancedOnly>`.
  Każdy ekran przechodzi przegląd „czy da się to zrobić bez widoku zaawansowanego”.
- **Bez ręcznego typowania danych:** użytkownik nie wpisuje nazw parametrów API ani typów —
  schemat wynika z wejść (OpenAPI/WSDL, wynik kroku, załączniki) albo proponuje go AI.
- Zakaz `<select>` (lint) — wybór przez kontrolkę z `design_system`.
- **Żadnych opisów** „o czym jest ekran” ani zapowiedzi („pojawi się wkrótce”) — tylko treść robocza.
- **Przypisy i wyjaśnienia pól trafiają do ikony (i)** (`InfoTip` z `design_system`), przy nagłówku albo etykiecie pola.
  Nie wstawiamy stałego tekstu `text-muted` pod polem ani pod nagłówkiem sekcji.
- **Ekran edycji istniejącego elementu** (agent, skill, wiedza, proces, usługa, MCP, usługa wyzwalająca, poświadczenie, szablon formularza, przewodnik) przekazuje `comments={{ kind, id }}` do `Page` albo `FormPage`: w nagłówku jest ikona komentarzy, a kolumna z nimi wysuwa się po prawej. Nowy rodzaj elementu z widocznością dostaje to samo.
- Ekran **nie powtarza nazwy z menu** (`PageHeader` = tytuł tylko dla czytników ekranu, widoczne są akcje).
- **Bez zbędnych okien:** dodawanie, edycja, kreatory i bloczki to podwidoki w treści (własna trasa,
  `FormPage`) z breadcrumbem powrotu (`PageHeader crumbs`); okno (`ConfirmDialog`) tylko do
  potwierdzenia operacji nieodwracalnej i do wyboru z dużych zbiorów (punkt wyżej). Wyjątek (D2, 2026-11-28): asystent AI pola tekstowego (`AiAssist`,
  prop `assist` w `TextField`, `TextArea`, `RichTextField`) otwiera małe okno z jednym polem polecenia, Enter wysyła.
- **Bez górnego paska:** logo w menu, konto i wylogowanie schowane na dole menu; przełączniki
  (motyw, widok zaawansowany) wyłącznie w Ustawieniach.
- **Każda lista zgłasza stan czatowi na ekranie** (`useAssistantList`, `FolderView` robi to sam). Pilnuje tego
  `view_assistant/tests/lists.test.tsx`.
- **Strony listy głównej ekranu są w nagłówku**, po lewej od akcji (`Pagination top`, własne przez `HeaderPager`). Listy w kartach
  i sekcjach mają strony pod sobą.
- **Listy rosną, więc każda ma strony, filtr alfabetyczny i własne widoki** (2026-12-15): kafelki w `FolderView` i `useClientList`
  (strony 12/24/48/96, pasek liter z „Ł” jako „L”, „#” dla cyfr), listy wierszy i dane z serwera w `Pagination kind="rows"`
  (25/50/100). Własny widok listy (`SavedViewsMenu` przy filtrach, `useSavedViews`) zapisuje szukanie, filtry, sortowanie, literę i kolumny tabeli
  w pamięci przeglądarki użytkownika. Rekordy obiektów mają widoki zapisywane na serwerze (kolumny, filtry). Nowa lista
  nie rysuje własnych przycisków „Dalej”.
- Kolejność elementów zmieniana przeciąganiem, nie przyciskami góra/dół.
- WCAG AA: kolory z tokenów `index.css`, etykiety pól, `aria-*`, widoczny fokus.
- Zakaz poziomego przewijania treści (test `no-horizontal-scroll`); tabele na wąskich ekranach → karty.
- Teksty UI przez `t("klucz")` (`shared/i18n.ts`).

### Nawigacja i przycisk „Wstecz” przeglądarki

- Po zapisie, usunięciu i anulowaniu formularza wracamy przez `navigate(..., { replace: true })` (albo `LinkButton replace`),
  żeby „Wstecz” nie prowadziło do wypełnionego już formularza.
- Stan, który użytkownik odbiera jako „inny ekran” (krok kreatora, zakładka z treścią), ma własny adres (ścieżka albo `?param=`).
- Ścieżki w kodzie są kanoniczne (`App.tsx`), użytkownik widzi zdania. Nowa trasa wymaga wpisu w
  `frontend/src/modules/links/routes.ts`. Nie czytaj `window.location.pathname`, tylko `useLocation`.
- Filtry i szukanie to stan lokalny, a nie wpis w historii. Nowy ekran zaczyna od góry, powrót przywraca pozycję (`AppShell`).

## 8. Praca agentów a koszt tokenów

- **Jeden agent naraz** (dwa tylko przy rozłącznych katalogach i krótkich zadaniach).
- Nie wznawiać agenta z dużą historią — uruchomić świeżego z krótkim zleceniem; źródłem prawdy
  jest repozytorium (`git status`, karta modułu, CHANGELOG), nie historia agenta.
- Zlecenia krótkie: punkty z kryteriami, ścieżki plików, komendy weryfikacji.
- **Raport końcowy ≤ 12 linii.**
- W trakcie — testy dotkniętych modułów; pełne `npm test` raz, na końcu.
- Niezależny przegląd tam, gdzie jest ryzyko (bezpieczeństwo, runtime CLI, parsery, silnik).

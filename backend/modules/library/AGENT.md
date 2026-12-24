# A37 — library (biblioteka plików agentów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (wymagania w `todo/mojepliki.md`).

## (a) Cel
Miejsce, w którym użytkownik po tygodniach znajdzie pliki wytworzone przez agentów (w rozmowach, w procesach i na
zlecenie), ułożone w folderach, z podglądem i pobraniem. Nie dotyczy plików, które człowiek dał agentowi
(`attachments/`).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03 (identity: widoczność, foldery, uprawnienia), A04 (audyt),
A05 (limit rozmiaru i czas przechowywania), A08 (`BuiltinTool`, `Grant`), A09 (`AgentRun`, hak `post_run`),
A10 (agent, grupy narzędzi), A17 (wpisy artefaktów).

## (c) Jak działa
1. **Kopia.** Hak `collector` (wpięty w `app/wiring.py` po haku artefaktów) kopiuje pliki z artefaktów przebiegu do
   `<data_dir>/library/<id>` (id nadaje serwer). Kopia nie zależy od katalogu roboczego, rozmowy ani przebiegu: po
   wyczyszczeniu rozmowy (30 dni) plik zostaje. Ten sam plik (ta sama treść, ścieżka i rozmowa albo proces) nie jest
   dodawany drugi raz. Plik większy niż `library.max_file_mb` (domyślnie 25) jest pomijany.
2. **Źródło.** `chat` (rozmowa), `process` (krok procesu), `agent` (ręczne uruchomienie, naprawa, delegacja),
   `tool` (zapis narzędziem `library_save`). `source_ref` to rozmowa albo przebieg procesu.
3. **Właściciel i widoczność.** Właściciel to osoba, która uruchomiła przebieg. Domyślnie prywatny. Udostępnianie jak
   inne zasoby (`/api/sharing/library_file/{id}/…`: wskazane osoby, grupy, publiczny). Biblioteka jest osobista:
   administrator nie widzi cudzych prywatnych plików (lista `scope=mine` to tylko własne, `shared` to udostępnione).
4. **Foldery.** Własne drzewo `folder_scope = "library"` (`/api/folders?scope=library`), przenoszenie
   `PATCH /api/library/files/{id}` (`folder_id` albo `clear_folder`). Usunięcie folderu przenosi pliki piętro wyżej.
5. **Uprawnienia.** `library.view` (lista, podgląd, pobranie, menu) i `library.manage` (przenoszenie, widoczność,
   usuwanie). Obie mają role robocze, audytor ich nie ma.
6. **Czyszczenie.** `sweep_loop` (węzeł prowadzący pracę w tle): raz na starcie dociąga istniejące artefakty
   (`backfill`, znacznik `<data_dir>/library/.backfilled` chroni przed przywróceniem usuniętych), potem co godzinę usuwa
   pliki starsze niż `library.retention_days` (domyślnie 365, 0 = bez limitu).
7. **Bezpieczeństwo pobierania.** Zawsze `attachment` z `nosniff`. Podgląd obrazu tylko przez `<img>` z CSP
   `default-src 'none'; sandbox`. Podgląd tekstu to zwykły tekst (do 200 kB). Ścieżka kopii jest liczona z id i
   sprawdzana (`stored_path`).
8. **Narzędzia agenta** (grupa `library` w skillu): `library_save` (tekst `content` albo plik z katalogu roboczego
   `source_path`, folder „A/B/C” z tworzeniem brakujących, do 50 zapisów na przebieg, wpis audytu
   `library.agent_save`), `library_search` (po nazwie i folderze, własne i udostępnione), `library_read` (tekst do 50 000
   znaków). Działają z uprawnieniami osoby z `Grant.user_id`: bez niej, bez `library.manage` (zapis) albo
   `library.view` (szukanie i odczyt) odmawiają. `source_path` nie wychodzi poza katalog roboczy (także dowiązaniem),
   pomija ukryte pliki i `attachments/`.

## (d) Granice — czego moduł NIE robi
- Nie przechowuje plików wgranych przez człowieka dla agenta.
- Nie wersjonuje plików (nowa wersja pliku w nowej rozmowie to nowy wpis).
- Nie indeksuje treści (szukanie po nazwie pliku i nazwie agenta).

## (e) Kryteria akceptacji i testy
- [x] plik agenta trafia do biblioteki i przeżywa usunięcie katalogu roboczego
- [x] cudzy plik to 404 (lista, pobranie, usunięcie), udostępnienie nadaje tylko odczyt
- [x] limit rozmiaru, czas przechowywania, jednorazowe dociągnięcie bez przywracania usuniętych
- [x] narzędzia agenta: foldery A/B/C, wyjście poza katalog, ukryte pliki, brak uprawnienia
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/library`
- Frontend: `cd frontend && npx vitest run src/modules/library`

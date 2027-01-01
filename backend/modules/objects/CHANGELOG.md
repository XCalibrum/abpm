# Changelog: objects (A22)

## 0.37.0 (2027-01-01)
- `External.changed_field`: pole daty zmiany rekordu zakłada usługę wyzwalającą „Rekord zewnętrzny” (`EXTERNAL_HOOKS`).
- `external.changed_since`: rekordy z datą zmiany od znacznika, od najstarszej.

## 0.36.0 (2027-01-01)
- Obiekt zewnętrzny z usługi z interfejsem. Prawa zapisu, których system nie ma, są odrzucane.
- Odczyt bez wybranej kolejności mówi o tym łącznikowi (`any_order`), więc system może oddać samą stronę.

## 0.35.0 (2027-01-01)
- Reguła walidacji może mieć warunki (`when`, jak filtr, z `empty` i `filled`) zamiast formuły.

## 0.34.0 (2027-01-01)
- Typ obiektu: klucz pola zawsze `object_type`, wymagany typ ma `default_type` dla nowych rekordów.

## 0.33.0 (2027-01-01)
- Obiekty zewnętrzne (`external.py`, migracja 0152): rekordy zostają w systemie usługi z łącznikiem, a strony, procesy i agenci używają ich jak zwykłych. Dodawanie, zmiana i usuwanie włączane osobno.
- `POST /objects/external/preview` (kolumny i proponowane pola), `PUT /objects/{id}/external`, `records.find` po samym id rekordu.

## 0.32.0 (2027-01-01)
- Pole wyboru: przejścia wartości (`transitions`), lista zależna (`controlled_by`, `dependency`, także łańcuchowo).
- Typ obiektu: pole `record_type` z `type_values` (wartości list dostępne dla typu).
- Reguły walidacji (`rules`, migracja 0151): formuła własnym interpreterem (`formula.py`), komunikat z tłumaczeniami
  (`object:<id>:rule:<klucz>`, język z `Accept-Language`). API PUT …/rules i POST …/rules/check.

## 0.31.0 (2026-12-31)
- Udostępnianie obiektów jak innych zasobów: prywatny (domyślnie dla nowych), publiczny, wskazani użytkownicy i grupy. Migracja 0148, obiekty sprzed niej zostają publiczne.
- Definicję zmienia tylko właściciel albo administrator (dotąd każdy z `object.manage`).
- `access.py`: zasady i dostępy pośrednie (agent, proces, strona, klient API, szybkie akcje, przewodniki, czat na ekranie).

## 0.30.0 (2026-12-29)
- `records.restore_record`: przywraca usunięty rekord (audyt `object_record.restore`), używa go „Cofnij” w czacie na ekranie.

## 0.29.0 (2026-12-29)
- Pole daty: `date_format` (data, data z godziną, godzina).
- Rezerwacje bez nakładania (`booking`, `PUT /api/objects/{id}/booking`): sprawdzane przy każdym zapisie, także równoczesnym (migracja 0133).

## 0.28.0 — 2026-12-28
- Pole `api_enabled` obiektu i `PUT /api/objects/{id}/api` (`set_api`, migracja 0126). `GET /api/objects?api=true&ids=`. `query_records(updated_after=)`, `audit_read(via='api')`.

## 0.27.0 — 2026-12-27
- Filtr po polu bez flagi „filtrowalne” liczy baza na kolumnie JSON (`scan.py`), bez wczytywania wszystkich rekordów do pamięci. Python zostaje dla pól poufnych, plików i nietypowych wartości warunku.

## 0.26.0 — 2026-12-26
- Konflikt zapisu: odpowiedzi mają `revision`, a `PUT …?base=` z nieaktualnej wersji kończy się `409 objects.stale` (ta sama treść i zapis bez `base` przechodzą, `app/core/revision.py`). Układy rekordu mają osobną wersję `layouts_revision` dla `PUT …/layouts?base=`.

## 0.25.0 — 2026-12-26
- Pochodzenie rekordu: `object_records.taint` (migracja `0112`), `records.mark_origin` i `records.origin`. Etykieta dotyczy całego rekordu i nie znika.
- Warstwa danych bliźniaka (`overlay.py`, port `Layer`): w przebiegu próbnym rekordy czyta się z bazy, a dodane, zmienione i usunięte zostają w warstwie próby, bez wyzwalaczy, blokad i audytu zapisu. Bez wpiętej warstwy praca na rekordach w próbie jest odrzucana.
## Niewydane

- Układ rekordu ma warunek `when`, wyrównanie i grafiki sekcji. `PUT /objects/{id}/layouts` zapisuje same układy, `layout_sections(obj, key, data)` wybiera układ pasujący do rekordu.

## 0.24.0 — 2026-12-23
- `locks`: blokady rekordów i dziennik cofania dla transakcji procesu. Zapis i usunięcie zablokowanego rekordu kończy się błędem `objects.record_locked`, odczyt nie czeka.

## Niewydane
- `records.CHANGE_HOOKS` i `RecordChange`: po utworzeniu i zmianie rekordu (z różnicą w danych) moduły dostają w tej samej sesji zmienione pola i przebieg zapisu (wyzwalacze rekordów A34).
- Nazwane układy widoku rekordu: `ObjectSpec.layouts` (`[{key, name, default, sections: [{title, columns, fields}]}]`, kolumna `object_defs.layouts`, migracja `0095`), `layout_sections(obj, key)` i `layout_keys(obj)`. Usunięte pole znika z układów.
- Historia dostępu do rekordu: odczyty przez krok „Odczytaj rekordy” i narzędzia agenta (`objects_search`, `objects_get`) zostawiają w audycie `object_record.read` z przebiegiem procesu (`run_id`), a `GET /objects/{id}/records/{rid}/access` je pokazuje. Wymaga A09.
- Kontekst szyfrowania pól poufnych zawiera id rekordu (zaszyfrowanej wartości nie da się przenieść do innego rekordu w bazie), starszy zapis nadal się otwiera. `reseal_confidential` przepisuje wszystkie rekordy (rotacja klucza).
- Eksport CSV chroni przed formułami także po spacjach, tabulatorze i końcu wiersza oraz w nagłówkach.

## 0.22.0 — 2026-12-15
- Sekcja układu ma `images` (do 5 grafik: `image_id`, `crop`, `width`, `alt`) pokazywanych nad polami sekcji.

## 0.21.0 — 2026-12-15
- Sekcja układu obiektu ma `halign` i `valign` (ułożenie elementów w komórkach), jak sekcja formularza.

## 0.20.0 — 2026-12-14
- Listy powiązane na widoku rekordu (`ObjectRelatedList`, migracja `0072`): obiekt podrzędny z polem „Odwołanie”, kolumny z hiperłączami, przełącznik uruchamiania procesów. API `related-lists` i `related-candidates`.

## 0.19.0 — 2026-12-08
- Widoki list rekordów (`ObjectListView`, migracja `0065`): nazwa, kolumny w kolejności, stały filtr i akcja „Uruchom proces”. `?view=` w liście rekordów i CSV (filtr widoku razem z filtrem użytkownika, CSV z kolumnami widoku).

## 0.18.0 — 2026-12-08
- `records.context_text`: rekord jako tekst dla agenta.

## 0.17.0 — 2026-11-30
- Układ formularza rekordu: `ObjectSpec.sections` (`[{title, columns 1..4}]`, migracja `0049`), także puste sekcje, bez wersjonowania (wygląd). Pominięte w zapisie = bez zmiany.
- Indeks wektorowy znosi stary zapis opcji (napisy), koniec wyjątków w `vectors.py`.
- Zmiana modelu osadzeń bez przebudowy: port `ModelName` (bieżący model z Ustawień), odświeżanie w tle przelicza partiami wektory z innego modelu, indeks nie jest kasowany.

## 0.16.0 — 2026-11-28
- „Dane z XBPM” (D5): `VectorIndex` (migracja `0048` `object_record_vectors`): tekst rekordu z etykiet pól (bez pól poufnych i ukrytych), osadzenia przez port `Embedder`, odświeżanie w tle na węźle prowadzącym (nowe i zmienione rekordy, zmiana definicji przez podpis pól, usunięte rekordy znikają), przebudowa, stan. Wyszukiwanie kosinusem, bez modelu osadzeń po słowach. Narzędzia MCP `objects_search` i `objects_get` (tylko obiekty wybrane w agencie, pola poufne jako `[POUFNE]`) i opis obiektów w prompcie (`abpm_data`). `GET /objects/vector-index`, `POST /objects/vector-index/rebuild` (settings.manage).

## 0.15.0 — 2026-11-28
- Pole poufne (`confidential`, D4): wartość szyfrowana w bazie kluczem jak dla poświadczeń (`crypto.seal`, kontekst `object:<id>:<pole>`), odszyfrowana przy każdym wczytaniu rekordu (zdarzenie ORM `load`), więc lista, strony, silnik i eksport widzą tekst jawny dla uprawnionych. Pole poufne nie może być unikalne ani odwołaniem albo plikiem, filtrowanie wyłączone (poza indeksem). Publikacja ze zmianą pól poufnych szyfruje albo odszyfrowuje zapisane wartości (`reseal_records`). `records.masked`: dla agentów `[POUFNE]`.

## 0.14.0 — 2026-11-26
- Wyrażenie filtra jako drzewo grup I/LUB z nawiasami (`app/core/filter_expr.py`: `FilterGroup`, `Condition`, głębokość 4, 50 warunków). `query_records` i `GET /objects/{id}/records?filters=` przyjmują drzewo albo dawną listę z `group`. Składniki głównej grupy I z polami z indeksem idą do SQL, reszta na zawężonym zbiorze.
- Naprawione szukanie `GET /objects?q=` (wcześniej błąd 500, bo warunek SQL był użyty w Pythonie).

## 0.13.1 — 2026-11-26
- `GET /objects?folder_id=` (`root` to poziom główny) do okna wyboru z folderami.

## 0.13.0 — 2026-11-26
- Pole typu `file` (Plik): rekord trzyma opis pliku z magazynu A25 (`id`, `name`, `content_type`, `size`). Przyjmuje odnośnik `{"$file": …}` z wyniku usługi, opis z `id` albo samo id, także jako tekst JSON. Nieistniejący plik to `objects.bad_file`. Pole nie może być unikalne ani filtrowalne, CSV pokazuje nazwę pliku.

## 0.12.0 — 2026-11-26
- ApiName obiektu da się zmienić po utworzeniu (`PUT` z innym `key`, kolizja `objects.key_taken`). Dawne klucze w `key_history` (migracja `0046`), `ids_by_key` rozpoznaje obiekt także po nich (import pakietu i strony).

## Foldery — 2026-11-25
- Obiekty w folderach (`folder_scope` `objects`, migracja `0045`): `folder_id` w odpowiedzi i `PATCH /api/objects/{id}/meta`.

## 0.11.0 — 2026-11-25
- `upsert_by_keys` działa także dla jednego pola filtrowalnego.

## 0.10.0 — 2026-11-25
- `records.upsert_by_keys`: dopasowanie rekordu po liście pól (unikalnych albo filtrowalnych), np. telefon, potem e-mail.

## 0.9.0 — 2026-11-24
- Szkic i publikacja: `fields` to szkic, `published_fields` i `published_version` wskazują wersję, według której działają rekordy, strony i silnik (kopia `live`, 409 `objects.not_published`). Endpointy `publish`, `versions/{n}/restore`, `discard-draft`, `GET ?live=true` (migracja `0040`).

## 0.8.0 — 2026-11-24
- Sortowanie i stronicowanie listy rekordów w SQL (pola tekst, liczba, data, wybór oraz daty zapisu), gdy filtry da się wykonać w SQL. Test na 100 tys. rekordów.

## 0.7.0 — 2026-11-24
- Pole typu `reference` (`ref_object`): odwołanie do rekordu innego obiektu, serwer sprawdza istnienie rekordu, odpowiedzi list i rekordu niosą `refs` z nazwami rekordów. Nie może być unikalne. Eksport definicji niesie id obiektu docelowego.

## 0.6.0 — 2026-11-24
- Opcje wyboru jako `{key, label}` (jak w formularzach): klucz powstaje z etykiety i jest stały, stary zapis `["A","B"]` wczytuje się z kluczem równym etykiecie; wartość rekordu to klucz (przyjmowana też etykieta).

## 0.5.0 — 2026-11-24
- Indeks pól filtrowalnych i unikalnych (`object_record_index`, migracja `0036`): filtry eq/ne/contains/zakresy i kontrola unikalności idą przez SQL, pozostałe filtry dopasowuje Python na zawężonym zbiorze. Przebudowa indeksu, gdy zmieni się zestaw takich pól.

## 0.4.0 — 2026-11-24
- `ObjectField.section`: pola pogrupowane w sekcje (widok obiektu i formularz rekordu).

## 0.3.0 — 2026-11-24
- Eksport i import definicji obiektu (`abpm.object/1`, bez rekordów): `GET /objects/{id}/export`, `POST /objects/import`.

## 0.2.0
- Rekordy (`ObjectRecord`, migracja `0034`): walidacja typami z `forms`, pola unikalne, filtry (eq, ne, gt, gte, lt, lte, contains), sortowanie, stronicowanie, miękkie usuwanie, upsert, eksport CSV; API `/api/objects/{id}/records`.

## 0.1.0
- Definicje obiektów z polami (typy z `forms`), wersje, audyt `object.*`, API CRUD, uprawnienie `object.manage`.

- Filtr rekordów ma `group`: warunki z tą samą liczbą > 0 tworzą grupę LUB, grupa 0 to osobny warunek (I).


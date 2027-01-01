# A22: objects (baza obiektów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · decyzje: [ADR-002](../../../docs/adr/ADR-002-baza-obiektow.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (typy pól i `slugify` z A20 `forms`).

## (a) Cel
Użytkownik definiuje typy obiektów z polami (jak encje w Salesforce). Rekordy i zapis z procesów dochodzą w fazie B.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A20, core.

## (c) Jak działa
1. `ObjectSpec`: nazwa, opis, pola (`text`, `textarea`, `number`, `date`, `boolean`, `choice`, `multi`, `reference`,
   `file`) z flagami „wymagane”, „unikalne”, „filtrowalne”. Klucz pola nadawany z etykiety, stały po zapisie.
   Pole `file` trzyma opis pliku z A25 `files` (bajty pod `GET /api/files/{id}`).
   Filtr po polu filtrowalnym albo unikalnym idzie po indeksie (`indexing.py`), po pozostałych SQL na kolumnie JSON
   (`scan.py`, te same reguły co `records.matches`, pilnuje ich `tests/test_scan.py`).
2. Każda zmiana pól = nowa wersja (`ObjectDefVersion`). Zmiana typu tylko na zgodny (`COMPATIBLE`).
3. Usunięte pole zostaje w definicji jako `hidden`, a jego klucz nie wraca do użycia.
4. ApiName obiektu (`key`) można zmienić przy zapisie (`objects.key_taken`, gdy zajęty). Dawny klucz trafia do
   `key_history`, a `ids_by_key` rozpoznaje obiekt po obecnym i dawnych kluczach (pakiet `transfer`, plik strony).

5. Lista powiązana (`related.py`) należy do obiektu nadrzędnego i wskazuje pole „Odwołanie” obiektu podrzędnego.
   Rekordy listy czyta zwykłe API rekordów obiektu podrzędnego z filtrem `pole = id rekordu`. Usunięte pole łączące
   daje `broken`, usunięcie któregokolwiek obiektu usuwa listę.

- Nazwane układy rekordu (`layouts`, wygląd bez wersji): `{key, name, default, when, sections: [{title, columns, halign,
  valign, images, fields}]}`. Klucz z nazwy, stały (wskazują go komponenty stron). Pierwszy od góry układ z pasującym
  `when` wygrywa, bez takiego domyślny, potem układ z pól. `PUT /{id}/layouts` zapisuje same układy.
  Usunięte pole znika z układów, a warunek z takim albo poufnym polem przestaje działać (`_pruned`).
  `layout_sections(obj, key, data)` daje sekcje `{title, columns, keys}`. Te same reguły ma `pickLayout` w przeglądarce.
- Sekcja układu może mieć `images` (do 5 grafik nad polami). To tylko wygląd, nie pola danych.

- Pochodzenie rekordu (`object_records.taint`): `foreign`, gdy zapisano w nim wartość spoza firmy. Zapisuje je silnik
  (`records.mark_origin`), odczytuje `records.origin`. Dotyczy całego rekordu i nie znika po poprawce.

## Reguły wartości (`values.py`)

Przejścia, listy zależne i typ obiektu to właściwości pól, więc działają od publikacji. Reguły walidacji (`ObjectDef.rules`)
działają od razu. Sprawdza je `create_record` i `update_record`, tylko dla tego, co zapis zmienia (reguły walidacji zawsze).
Dozwolone wartości i strzałki liczy też przeglądarka (`frontend/src/modules/objects/valueRules.ts`), zmiany w obu miejscach.
Formuły to wyrażenia w składni Pythona z własnym, ograniczonym interpreterem (`formula.py`), nie Starlark.

## Dostęp

Dwie warstwy: uprawnienie roli (`object.*`, `record.*`) i widoczność obiektu (`access.py`). Widoczny obiekt pozwala
czytać i zmieniać rekordy według uprawnień, definicję zmienia właściciel albo administrator. **Każde nowe miejsce,
które czyta albo zapisuje rekordy, musi sprawdzić widoczność** i wiedzieć, kto jest patrzącym:

- API i Narzędzia ABPM: zalogowany człowiek (`access.load`),
- agent („Dane z XBPM”): człowiek uruchamiający przebieg, bez niego tylko publiczne,
- proces: właściciel procesu, a kto podaje rekord przy starcie, też musi widzieć obiekt,
- strona: autor (odbiorcy strony czytają jej dane), widz tylko z `object.manage` musi sam widzieć obiekt,
- klient API: osoba, która go dodała.

Tytuły rekordów z niewidocznego obiektu w polach „Odwołanie” zostają identyfikatorami (`labels_for`).

## (d) Granice
- W przebiegu próbnym (bliźniak, A43) zapis idzie do warstwy próby (`overlay.py`), a odczyt łączy bazę z warstwą. Nowe zapytanie
  o rekordy używane przez kroki procesu musi uwzględnić `overlay.active()`.
- Nie zna procesów ani stron. Zależy od `forms` tylko dla typów pól i `slugify`.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/objects`

## Dopasowanie po kilku polach
`records.upsert_by_keys` (dopasowanie po liście pól).

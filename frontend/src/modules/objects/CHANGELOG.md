# Changelog: objects (F11)

## 0.33.0 (2027-01-01)
- Karta „Wyzwalacz zmian” obiektu zewnętrznego: pole daty zmiany zakłada usługę „Rekord zewnętrzny” i prowadzi do niej.

## 0.32.0 (2027-01-01)
- Nowy obiekt zewnętrzny wybiera też usługi z kompletnym interfejsem.

## 0.31.0 (2027-01-01)
- Obiekt zewnętrzny ma zieloną odznakę na liście, przy rekordach i przy wyborze obiektu na stronie.
- Lista obiektów ma filtr „Wewnętrzne” i „Zewnętrzne”.

## 0.30.0 (2027-01-01)
- Diagram przejść: „Automatycznie” układa po każdej zmianie strzałek i wartości.

## 0.29.0 (2027-01-01)
- Diagram przejść: przycisk „Ułóż” układa wartości warstwami od startowych.

## 0.28.0 (2027-01-01)
- Reguła walidacji: warunek budowany jak filtr danych, formuła tekstowa tylko w widoku zaawansowanym.
- Tłumaczenia przy nazwach typów i przy komunikacie od razu po utworzeniu reguły.

## 0.27.0 (2027-01-01)
- Typ obiektu: bez ApiName (zawsze `object_type`) i bez kluczy typów na ekranach, w ustawieniach pola tylko przejścia i strona typów.
- Wymagany typ ma domyślny: nowy rekord dostaje go w formularzu i przy każdym zapisie.

## 0.26.3 (2027-01-01)
- Listy wyboru: zdefiniowane przejścia i zależność oznaczone ptaszkiem i kolorem, bez liczb i opisów pod nazwą pola.

## 0.26.2 (2027-01-01)
- Diagram przejść: kierunek strzałki to kierunek ciągnięcia, z dowolnej kropki. Klik w strzałkę pokazuje krzyżyk, działa też Delete.
- Podstrony list wyboru bez tekstów o szkicu i wartościach początkowych.

## 0.26.1 (2027-01-01)
- Diagram przejść: strzałkę można puścić na całym kafelku, nie tylko na kropce. Kafelek pod kursorem się podświetla.

## 0.26.0 (2027-01-01)
- Nowy obiekt zewnętrzny (`/config/objects/new-external`): usługa z łącznikiem, tabela albo zapytanie, klucz wiersza, prawa zapisu i pola z kolumn.
- Edytor obiektu zewnętrznego: karta „Źródło” (działa od razu), kolumna przy polu, tylko typy, które źródło udźwignie. Bez typów obiektu, wyzwalaczy rekordów, API i eksportu definicji.
- Dane obiektu: przyciski dodawania i usuwania oraz edycja rekordu zależą od praw zapisu źródła.
- Edycja rekordu: dochodzące tłumaczenia nie wczytują rekordu drugi raz i nie nadpisują wpisanego tekstu.

## 0.25.0 (2027-01-01)
- Diagram przejść wartości (przeciąganie, jak schemat procesu), lista zależna i typy obiektu na pulach wartości.
- Reguły walidacji: karta i podstrona z formułą, komunikatem i tłumaczeniami.
- Formularze rekordu pokazują tylko dozwolone wartości. Wyczyszczone pole przy edycji rekordu teraz się zapisuje.

## 2026-12-31
- Kłódka udostępniania na kafelku obiektu, filtr „Moje / Publiczne”. Cudzy obiekt otwiera się jako podgląd pól.
- Z edytora obiektu zniknęła karta „Rezerwacje”. Nakładanie ustawia się w komponencie kalendarza na stronie.

## 0.24.0 (2026-12-29)
- Lista rekordów i formularz zgłaszają stan czatowi na ekranie (`useAssistantView`): filtry, szukanie, widok, sortowanie, kolumny, strona i pola formularza.

## 0.23.0 (2026-12-29)
- Edytor obiektu: karta „Rezerwacje” (terminy bez nakładania) i zapis daty z godziną w polu „Data”.

## 0.22.0 — 2026-12-28
- Karta „API” w edytorze obiektu: przełącznik pobierania rekordów, adres i klienci z dostępem (odpięcie).

## 0.21.0 — 2026-12-26
- Edytor obiektu i układu rekordu: wybór przy konflikcie zapisu, znacznik „X edytuje” i odświeżanie.

## Niewydane

- Układy rekordu edytuje się na podstronie (`layouts/_new|:key`) kreatorem formularza (`FormBuilder layout`) z warunkiem „Kiedy się pojawia” (`pickLayout`). Lista w edytorze obiektu ustala pierwszeństwo.

## 0.20.0 — 2026-12-21
- Karta „Układy rekordu” w edytorze obiektu: nazwane układy (sekcje, kolumny, pola w kolejności), jeden domyślny. Domyślny układ prowadzi formularz rekordu w Danych obiektu (wymagane pola spoza układu dochodzą na końcu, `withLayout`).
- `RecordFields` przyjmuje gotowe `refOptions` (bez pobierania rekordów obiektów docelowych).

## 0.19.0 — 2026-12-20
- „Procesy z tym rekordem” tylko w widoku zaawansowanym, zwijana sekcja bez ładowania do rozwinięcia: zbiorczo per proces, przebiegi procesu stronami, stan rekordu przy starcie po kliknięciu. Z widoku rekordu zniknął przycisk „Dodaj listę powiązaną” (listy dodaje się w edytorze obiektu).

## 0.18.0 — 2026-12-17
- Szybkie akcje (A34 `quick_actions`): karta „Szybkie akcje” w edytorze obiektu (kolejność strzałkami, uwagi przy akcji), podwidok akcji (etykieta, opis, ikona, proces w oknie wyboru, dane wejściowe z pól rekordu, stałe albo „Ten rekord”, reguła widoczności), menu z ikoną błyskawicy na widoku rekordu.

## 0.17.0 — 2026-12-15
- Grafiki sekcji (`images`): w kreatorze elementy „Grafika” na początku sekcji, w formularzu rekordu nad polami.

## 0.16.0 — 2026-12-14
- Listę powiązaną dodaje się w kreatorze obiektu z palety „Dane” (element „Lista powiązana”), ustawienia w oknie, bloczki pod sekcjami. Osobnej karty pod kreatorem już nie ma.
- Lista rekordów: kolumny „Odwołanie” są odnośnikami do wskazanego rekordu.

## 0.15.0 — 2026-12-14
- Listy powiązane pod rekordem i w edytorze obiektu, z podwidokiem konfiguracji (`/config/objects/:id/related/:listId`).
- Zaznaczanie wielu rekordów (lista obiektu i listy powiązane) i „Uruchom proces” dla zaznaczonych.
- Przejście między rekordami czyści stan formularza rekordu.

## 0.14.0 — 2026-12-08
- Formularz rekordu korzysta z domyślnego edytora pól wielowierszowych.

## 0.13.0 — 2026-12-08
- Widoki list rekordów: wybór nad tabelą (`?view=`, ostatni zapamiętany), podwidok z kolumnami (przeciąganie), filtrami i przełącznikiem „Uruchom proces”.
- Ikona „Uruchom proces” w każdym wierszu listy.
- Strony po 25, 50 albo 100 rekordów (`?page=`) zamiast „Pokaż więcej”.
- Wartość filtra dobrana do typu pola (lista opcji i rekordów, tak/nie, data, liczba).

## 0.12.0 — 2026-12-08
- Przy rekordzie przycisk „Uruchom proces” z listą procesów przyjmujących ten obiekt.

## 0.11.0 — 2026-12-08
- Pola i sekcje obiektu układa się w kreatorze formularza znanym z procesów (paleta, płótno, ustawienia pola, podgląd formularza rekordu). `builder.ts` tłumaczy definicję obiektu na model kreatora.
- Długi tekst w formularzu rekordu to edytor WYSIWYG (`FormFill rich`, wartość jako Markdown).

## 0.10.0 — 2026-12-07
- `RecordFields`: tryb tylko do odczytu.

## 0.9.0 — 2026-11-30
- Edytor obiektu: sekcje jako boxy z kolumnami (przyciski - i +), dodawanie, usuwanie i przeciąganie sekcji, pola przeciągane między sekcjami i w sekcji. Formularz rekordu (nowy i edycja) w tym układzie (`layout.ts`, `layoutOf`).

## 0.8.0 — 2026-11-28
- Przełącznik „Poufne” w oknie pola obiektu: wyłącza „Unikalne” i „Filtrowalne” (z wyjaśnieniem), niedostępny dla pliku i odwołania.

## 0.7.0 — 2026-11-26
- `RecordFields` i `useRefOptions` (`RecordFields.tsx`): kontrolki rekordu (z polem Plik i Odwołanie) wspólne dla formularza rekordu i zadań, `formFor` przeniesiony tam.

## 0.6.0 — 2026-11-26
- Lista rekordów: filtr przez `FilterBuilder` (dowolne pola, grupy I/LUB), szukanie dokłada warunek do drzewa.

## 0.6.0 — 2026-11-26
- Typ pola „Plik”. Tabela rekordów pokazuje miniaturę obrazu (klik otwiera plik), inne pliki jako nazwę z ikoną. Formularz rekordu: podgląd, „Wybierz plik” (wysyłka do `POST /api/files`), „Usuń plik”.

## 0.5.0 — 2026-11-24
- Edytor obiektu: stan szkicu, Opublikuj, Odrzuć zmiany, historia z przywracaniem; widok danych używa opublikowanych pól; znacznik wersji na kafelku.

## 0.5.0 — 2026-11-24
- Edytor opcji wyboru: etykieta pierwsza, klucz generowany z niej (podgląd), lista opcji zamiast pola z przecinkami; widok danych pokazuje etykiety.

## 0.4.0 — 2026-11-24
- Widok obiektu: pola w sekcjach, dodawanie i edycja pola w oknie, zmiana nazwy sekcji, kolejność i sekcja przeciąganiem.

## 0.3.0 — 2026-11-24
- Importuj i Eksport definicji obiektu.

## 0.2.0
- Widok danych obiektu: tabela rekordów z filtrem po polach filtrowalnych, dodawanie i edycja rekordu (`FormFill`), usuwanie, eksport CSV.

## 0.1.0
- Konfiguracja → Obiekty: lista kafelków i edytor pól (typ, wymagane, unikalne, filtrowalne, opcje wyboru).

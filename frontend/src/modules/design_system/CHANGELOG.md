# CHANGELOG — design_system

## 0.61.0 (2027-01-02)
- `EntryList`: `onInsert` dodaje przy pozycji przycisk, który wstawia następną zaraz pod nią.

## 0.60.0 (2027-01-01)
- `TileActions`: `undeletable` chowa kosz elementu, który usuwa coś innego.

## 0.59.0 (2027-01-01)
- `AiAssist`: własne wywołanie AI (`ask`), opis w oknie (`intro`) i napis przy przycisku (`triggerText`).

## 0.58.0 (2027-01-01)
- `LoadingOver`: loader nad przygaszoną treścią odczytywaną od nowa. `ProgressIndicator` ma `compact` (jedna niska linia).

## 0.57.0 (2027-01-01)
- `FilterBuilder`: `extraOps` (np. „puste” i „niepuste” bez pola wartości).

## 0.56.1 (2027-01-01)
- `FolderView.extraActions` dostaje `withFolder`: własny przycisk tworzenia zakłada element w otwartym folderze.

## 0.56.0 (2027-01-01)
- `CodeEditor`: wspólny edytor kodu (numery linii, kolory, podpowiedzi, błędy z miejscem). Długa linia się zawija, bez poziomego paska.

## 0.55.0 (2026-12-31)
- `StringListField`, `KeyValueField`, `EntryList`: listy zamiast pól „po linii”, dodawanie i zmiana w oknie, usuwanie, kolejność przeciąganiem albo strzałkami.

## 0.54.0 (2026-12-31)
- Ekran tylko do oglądania (`ReadOnlyProvider`, `useReadOnly`, `Editing`): bez uprawnienia do zmiany lista, kafelki, formularz, import, eksport, udostępnianie, ikona, wybór z biblioteki i odpięcia nie pokazują przycisków, a pola formularza są zablokowane. `FolderView.viewActions`: akcje widoczne także przy samym podglądzie.

## 0.53.0 (2026-12-31)
- Pasek liter listy głównej jest w nagłówku ekranu, wyrównany do lewej, w jednym wierszu ze stronami i akcjami (`AlphaBar top`). Listy w kartach mają go dalej pod szukaniem.

## 0.52.0 (2026-12-31)
- `FormPage`: opcja `sections` pokazuje sekcje formularza bez wspólnej karty bez tytułu.

## 0.51.0 (2026-12-31)
- `FolderView`: `header` (np. zakładki nad listą) i `folders={false}` dla list bez katalogów.

## 0.50.0 (2026-12-31)
- `FolderView` potrafi pokazać wskazany element (`shared/spotlight`): zawiesza zapamiętane filtry, otwiera jego folder i stronę, a `Tile` dostaje obramowanie.

## 0.49.0 (2026-12-31)
- Edycja zapisuje się sama: `FormPage` z `autoSave` albo `auto` nie ma „Zapisz” i „Anuluj”, pokazuje tylko nieudany zapis. Nowe: `useAutoSave`, `AutoSaveStatus`.
- `TextField`: podpowiedzi `suggestions`.

## 0.48.1 (2026-12-31)
- `RelatedList`: przy pozycji z adresem jest ikonka przejścia do elementu.

## 0.48.0 (2026-12-31)
- `FilterBar` pamięta rozwinięcie panelu filtrów dla ekranu: po powrocie jest tak, jak został zostawiony.

## 0.47.1 (2026-12-31)
- `FolderView` odświeża listę po zmianie zrobionej przez czat na ekranie.

## 0.47.0 (2026-12-30)
- Filtry list: można wybrać kilka wartości naraz (`MultiSegmented`, `MultiChoiceField`, `EntitiesFilter`). Wspólny układ panelu (`FilterRow`), opcje jako osobne, rozsunięte przyciski (`Segmented chips`).

## 0.46.0 (2026-12-30)
- Główna akcja elementu listy (`Tile main`, `MainAction`): zakładka z ikoną w prawym dolnym rogu kafelka, w tabeli własna wąska kolumna przed pozostałymi akcjami. Bez `main` jest to „Edytuj” z `TileActions` (ołówek u góry wtedy znika) albo „Otwórz” (gdy są inne akcje).

## 0.45.1 (2026-12-30)
- `Card`: kliknięcie w tytuł (także ikonę i podgląd treści) zwija i rozwija sekcję.

## 0.45.0 (2026-12-30)
- Strony i liczba pozycji listy głównej ekranu są w nagłówku, po lewej od przycisków akcji (`Pagination top`, `HeaderPager`). Listy w kartach mają je dalej pod sobą.

## 0.44.0 (2026-12-30)
- `InputField`, `TextArea` i `RichTextField`: `translateFrom` (język wartości pola) dla ikony tłumaczeń.

## 0.43.0 (2026-12-29)
- `FolderView` zgłasza stan czatowi na ekranie (`useAssistantList`). Filtry mogą mieć opis dla agenta (`assistant`), nowe `entityResolver`, `useClientList` oddaje `params`.

## 0.42.0 — 2026-12-29
- `RichTextField`: poprawka, w trybie tekstu dało się pisać tylko z `onChange` (sam `onCommit` cofał znaki).
- `RichTextField`: `inserts` (wstawki w miejsce kursora). `FieldTranslations`: `original` (język wartości) i eksport z modułu.

## 0.41.0 — 2026-12-27
- `FolderView` odświeża także listę stronicowaną na serwerze (`refreshMs`).
- `PickerSource` może dać dymek pozycji (`title`), `EntityFilter` ma własny napis braku wyboru (`noneLabel`).

## Niewydane
- Filtry, szukanie i wybrana litera list są zapamiętane w ciasteczku `abpm_filters` (`useFilterState` z `@/shared/filterState`), osobno dla użytkownika i ekranu. `AlphaBar` z wybraną literą nie znika.
- `ImageView`: opcjonalne `src` dla zdjęć spoza API aplikacji (strony publiczne).
- `TileGrid` i `FilterBar`: `without` ukrywa kolumny tabeli, które dla listy nic nie znaczą.
- Ikona `mail` w `menu.icon` dodatku (moduł shell).
- `HtmlEditor` i `HtmlView`: WYSIWYG z wartością HTML (link, cytat, zdjęcia z pliku, schowka i upuszczenia) dla treści czytanych poza XBPM, np. e-maili z dodatku Mail.
- Okno udostępniania: wyjaśnienia pod ikonami (i), przy osobie i grupie data nadania i kto nadał. Udostępnianie przewodnika i wyzwalacza bez eksportu nie kończy się już błędem. `InfoTip` widać nad oknami modalnymi.
- Zapisany widok i kolumny list biorą ścieżkę z routera, nie z paska adresu (ten pokazuje zdanie), więc dawne ustawienia zostają.
- `FolderView`: opcjonalne `kinds`, filtr po rodzaju w panelu „Filtry” (usługi wyzwalające, usługi zewnętrzne, poświadczenia, wiedza). Wybrany rodzaj pokazuje pasujące elementy ze wszystkich folderów i zapisuje się we własnych widokach.
- Sortowanie list (`FolderView`, także z nagłówków tabeli) jest zapamiętane w przeglądarce osobno dla każdego użytkownika i strony (`useListSort`, `setListUser`).
- Listy z kafelkami: przełącznik kafelki / tabela (`FilterBar viewToggle`, `useListView`, osobny wybór dla każdej listy w ciasteczku `abpm_list_views`). `TileGrid` i `Tile` same renderują tabelę (nazwa, opis, informacje, twórca, edytujący, akcje), foldery tylko z nazwą.
- `InputField`: opcjonalne `translateRef` (ikona wartości w innych językach), `Tile`: `title` może być węzłem.
- `TextField`: opcjonalne `info` (ikona (i) przy etykiecie).

## 0.40.0 — 2026-12-26
- Własne widoki listy to menu przy filtrach (`SavedViewsMenu` zamiast `SavedViewsBar`, bez osobnej linii, widoczne tylko gdy są widoki albo jest co zapisać). Widok tabeli ma wybór i kolejność kolumn (`ColumnsMenu`, `useListColumns`, `TileGrid columns`, `Tile cells`), zapisywane dla użytkownika i w widoku. `FolderView`: tryb stron z serwera (`fetchPage`, `filters`, `columns`), `EntityFilter`, `yesNoFilter`, `Popover`. `useClientList` zwraca też `views`.

## 0.39.0 — 2026-12-24
- Udostępnianie folderu z kafelka i z widoku folderu, cudze foldery bez akcji zmiany.

## 0.38.0 — 2026-12-16
- `PickerChoiceField`: opcjonalne `labelHidden` — etykieta tylko dla czytników, gdy pole siedzi w karcie o tym samym tytule (jak `RichTextField`).

## 0.37.0 — 2026-12-15
- `FolderView`: opcjonalne `toggles` — przełączniki filtrów w panelu „Filtry” (np. „tylko wymagające autoryzacji”); aktywne filtry są podsumowane na przycisku.

## 0.36.0 — 2026-12-15
- Komentarze elementu: `Page` i `FormPage` przyjmują `comments={{ kind, id }}` (ekran edycji istniejącego elementu). W nagłówku jest ikona z licznikiem, po kliknięciu po prawej wysuwa się kolumna z komentarzami (dodawanie, zmiana i usuwanie własnych, poszerzanie, edytor WYSIWYG `CommentEditor`). Stan otwarcia pamiętany, a stan nawigacji `showComments` (z kroku przewodnika) otwiera kolumnę.
- `ExportLink` pyta w oknie, czy dołączyć komentarze do pliku.

## 0.35.0 — 2026-12-15
- `ShareButton` i `ShareDialog`: kłódka na kafelku otwiera okno udostępniania (prywatny/publiczny z zależnościami, osoby z dostępem wybierane w oknie z szukaniem i stronami). `TileActions.sharing` używa ich zamiast przełączania jednym kliknięciem.

## 0.34.0 — 2026-12-15
- Listy: `Pagination` (numery stron, rozmiar strony), `AlphaBar` (filtr alfabetyczny), `SavedViewsBar` i `useSavedViews` (własne widoki listy), `useClientList` dla list wczytywanych w całości. `FolderView` ma strony, filtr liter i widoki.

## 0.33.0 — 2026-12-15
- Biblioteka zdjęć: `ImageView` (kadr i szerokość), `ImagePicker` (okno z szukaniem, stronami, wgrywaniem, zmianą nazwy i usuwaniem), `ImageEditor` (ramka kadru z uchwytami, klawiatura, szerokość, podgląd), `ImageSetupField`, `imageCrop`.

## 0.32.0 — 2026-12-08
- `TextArea` bez `mono` to edytor WYSIWYG (`RichTextField`). Edytor nie koduje już `&`, `<`, `>` ani podkreśleń w środku słów poza kodem (`plainChars`).

## 0.31.0

- `PickerField modalOnly`: wybór zawsze w oknie.

## 0.30.0 — 2026-12-08
- `AuditCard` przyjmuje `extra` (dodatkowe wiersze dt/dd w karcie „Informacje”); karta pokaże się także bez `created_at`, jeśli jest samo `extra`.

## 0.29.0 — 2026-12-08
- `RelatedList`: z `empty` pokazuje kartę także dla pustej listy.

## Stan publikacji na kafelku (2026-12-08)
- `Tile version={…}`: nieopublikowany element ma kreskowany cały kafelek i bursztynową ramkę, opublikowany ze zmianami w szkicu kreskowany górny pas, oba z plakietką. Używają go listy procesów, obiektów i stron.

## Pole hasła (2026-12-08)
- `TextField` przyjmuje `type="password"`.

## 0.29.0 — 2026-12-01
- Asystent AI domyślnie w każdym `RichTextField` i `TextArea` (główne zadanie, zasady, forma wyniku, polecenia kroków, opisy, uwagi). `assist={false}` wyłącza. Pola `mono` (JSON, klucze, certyfikaty) są bez asystenta, żeby ich treść nie szła do AI. Klasa układu pola (`className`) trafia na opakowanie asystenta, więc pole w wierszu flex dalej się rozciąga.

## 0.28.0 — 2026-11-30
- Własne ikony elementów: `IconField` (wgranie z dysku, przeciągnięcie albo wklejenie obrazu, kadr, „Przytnij” wraca do oryginału, usunięcie), `ImageCropper` (kadr w kwadratowej ramce: przeciąganie, kółko i suwak powiększenia, obrót, cały obraz, wypełnij, tło, klawiatura, podgląd 60/40/20 px), `renderIcon` i `loadImage` (ikona 128 px WebP z pomniejszaniem wielokrokowym, oryginał zmniejszony do 1600 px), `useElementIcon` i `TileIcon of={…}` (obraz zamiast ikony domyślnej). Wszystkie kafelki i formularze elementów mają ikonę (agent, skill, wiedza, proces, usługa, MCP, poświadczenie, obiekt, strona, usługa wyzwalająca, użytkownik).

## 0.27.0 — 2026-11-30
- Wspólna klasa `.link` (w `index.css`) dla odnośników między elementami: spokojny tekst w kolorze treści z cienką linią, akcent dopiero na najechaniu. Zastosowana w `RelatedList`, `ToggleList`, `PickerField`, `AiAssist` i we wszystkich linkach modułów (nazwy w kartach powiązań, linki w treści, czacie i w tabelach). Błękitny akcent zostaje przyciskom, menu, zaznaczeniom i statusom.

## 0.26.0 — 2026-11-30
- `FilterBuilder`: „Dodaj warunek” i „Dodaj grupę” stoją w nagłówku grupy (jedna linia z przełącznikiem I/LUB i nawiasem), nie pod listą warunków. Porównanie warunku pokazuje się dopiero po wybraniu pola i ma krótkie symbole (`=`, `≠`, `>`, `≥`, `<`, `≤`, zawiera) zamiast słów.

## 0.25.0 — 2026-11-28
- `AiAssist` i prop `assist` w `TextField`, `TextArea`, `RichTextField`: ikona AI w rogu pola, małe okno z jednym polem polecenia (Enter wysyła, wyjątek D2 w AGENT-COMMON §7), w trakcie klepsydra i zablokowane pole z delikatnym loaderem, po wyniku „Cofnij”.

## 0.24.0 — 2026-11-28
- `Modal`: opcjonalne `icon` i `kicker` (rodzaj nad tytułem, np. typ pola).

## 0.23.0 — 2026-11-26
- `FullScreenView`: podwidok na cały ekran z breadcrumbem, otwierany bez zmiany adresu i na stosie warstw okien (niezapisane zmiany pod spodem zostają, działa też nad oknem ustawień pola).

## 0.22.0 — 2026-11-26
- `InfoTip`: ikona informacji z podpowiedzią po najechaniu, fokusie i dotknięciu (telefon), w granicach okna. `Card` ma `info` (ikona przy tytule).
- `FieldPickerDialog`: okno wyboru pola z edytora filtrów udostępnione innym modułom (szukanie, ostatnio używane, własny tytuł).

## 0.21.0 — 2026-11-26
- `FilterBuilder`: wspólny edytor filtra. W miejscu wyrażenie w jednej linii, np. „(Status = Nowe LUB Status = Otwarte) I Kwota > 1000”, i „Edytuj filtr”. W oknie grupy I/LUB z nawiasami (do 4 poziomów, 50 warunków), pole z osobnego okna z szukaniem i ostatnio używanymi, wartość stała albo z `renderValue`, etykiety „Warunek 2 w grupie 1”. `filterExpr.ts`: typy, konwersja dawnej listy, opis tekstem.

## 0.20.0 — 2026-11-26
- `PickerChoiceField`: jednokrotny wybór z biblioteki (do 5 lista w miejscu, więcej przycisk z bieżącą wartością i okno z drzewem folderów i szukaniem).

## 0.19.0 — 2026-11-26
- `ChoiceField`: przycisk z bieżącą wartością zawija pełną nazwę zamiast ją ucinać.
- `RichTextField`: przełącznik „Tekst / Edytor”. Tekst z formatowaniem spoza edytora (tabele, HTML, linki, obrazy, nagłówki 4 do 6, blok kodu z językiem, albo cokolwiek, co edytor zmieniłby po wczytaniu) edytuje się jako Markdown, bez strat. `labelHidden` dla pola w karcie o tym samym tytule.
- `Card`: `initialCollapsed` (zwijanie bez zapamiętywania) i `summary` (podgląd treści w nagłówku zwiniętej karty).

## 0.18.1 — 2026-11-26
- `TransferKind` obejmuje `mcp` (eksport serwera MCP przez `ExportLink`).

## 0.18.0 — 2026-11-25
- `FolderView`: `extraActions` (własne przyciski obok „Nowy folder”, np. import z pliku). Foldery mają też usługi wyzwalające, obiekty i strony (edycja).

## 0.17.0 — 2026-11-25
- `RelatedList` stronicuje po 10 pozycji (zakres „od–do z N”, przyciski poprzednia/następna), dotyczy wszystkich list powiązań.

## 0.16.0 — 2026-11-24
- `VersionKit`: `VersionStatus`, `VersionActions`, `PublishPage`, `HistoryPage` dla elementów ze szkicem i publikacją.

## 0.15.0 — 2026-11-24
- `AuthorLine`/`AuditCard`, `Tile` z propsem `audit`, `FormPage` z propsem `audit`, sortowanie „Ostatnio zmienione” w `FolderView`.

## 0.14.0 — 2026-11-24
- `Page` i `FormPage` z propsem `wide` (treść na całą szerokość ekranu).

## 0.13.0 — 2026-11-24
- `Segmented`: opcja `iconOnly` (same ikony, nazwa w `aria-label` i `title`).

## 0.12.0 — 2026-11-24
- `FolderView`: kafelek folderu ma przycisk usuwania (obok edycji), a widok folderu przycisk usuwania także dla niepustego. Potwierdzenie mówi, że zawartość trafia piętro wyżej.

## 0.11.3 — 2026-11-24
- `Switch` jest elementem blokowym (`flex w-fit`): kolejne przełączniki ustawiają się jeden pod drugim i nie nachodzą na siebie.

## 0.11.2 — 2026-11-24
- `FormPage`: „Anuluj” nie dokłada wpisu do historii (`replace`). `Tabs`: zakładki zawijają się zamiast przewijać poziomo (reguła M68).

## 0.11.1 — 2026-11-24
- `FolderView`: opcjonalne `extraActions` dodane i usunięte w tej samej wersji (niepotrzebne).

## 0.11.0 — 2026-11-24
- `Tabs` (podmenu ekranu) i `ModelField` (wybór modelu wykonawcy: ≤ 4 modele przełącznik w miejscu, więcej — pole z oknem: szukanie, strony, „Domyślny” jako pierwszy wiersz, nazwa wpisana ręcznie).

## 0.4.0 — 2026-11-24
- `FolderView` / `FolderFormPage`: wspólny widok zasobów jak katalogi (kafelki, breadcrumb, „Wyżej”, przeciąganie, szukanie po wszystkich folderach) dla agentów, procesów, skilli i wiedzy; `FilterBar`, `Tile` z przeciąganiem.

## 0.10.0 — 2026-11-23
- `FormPage.below` i `RelatedList` wyświetlają drugorzędne powiązania w osobnej karcie pod formularzem.

## 0.9.1 — 2026-11-23
- Kafelki pokazują metadane w maksymalnie dwóch wierszach bez obcinania zawiniętego tekstu.

## 0.9.0 — 2026-11-23
- `Tile` obsługuje opcjonalną akcję niezależną od linku kafelka.

## 0.8.0 — 2026-11-23
- `Switch` i `ToggleList` obsługują zablokowane, zaznaczone pozycje.

## 0.7.0 — 2026-11-23
- `RichTextField`: wyraźniejszy pasek formatowania, sekcje jako wyróżnione bloki i osobna akcja bloku kodu.

## 0.6.0 — 2026-11-23
- `Modal` — okno podglądu tylko do odczytu (np. agent z ustawień kroku); formularze edycji zostają podwidokami.
- `RichTextView` — tekst Markdown tylko do odczytu z kolorami sekcji i punktów jak w edytorze.

## 0.5.0 — 2026-11-23
- `FormPage`: `aside` — treść obok formularza (na wąskim ekranie pod nim).


## 0.4.0 — 2026-11-23
- `RichTextField`: edytor WYSIWYG (Tiptap + Markdown) z paskiem: sekcja, podsekcja, punkty, numeracja, pogrubienie, kursywa, kod; Tab/Shift+Tab — poziom podpunktu. Sekcje i poziomy list w kolorach (`--lvl1..3`, jasny i ciemny motyw). `onChange` (formularze) albo `onCommit` (po wyjściu z pola).

- Każdy ekran na całą szerokość okna (bez `max-w-6xl`, bez prop `wide`). `ExportLink` i `ImportButton` (eksport i import elementów przez `/transfer`), `FolderView` ma prop `transfer`.

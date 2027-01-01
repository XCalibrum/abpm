# design_system — wspólne kontrolki UI

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.11.0 · **Źródło:** kopia — xbpm `modules/design_system` (`Button`,
`ErrorBoundary`, `ProgressIndicator`, `ConfirmDialog`, `modalLayer`); nowe: `Switch`, `PageHeader`, `EmptyState`, `Segmented`, `TextField`, `InputField`, `TextArea`, `ChoiceList`, `FormPage`, `LinkButton`, `RelatedList`.
Kolejne kontrolki xbpm (`ModalSearch`, `FormDialog`, `Tabs`, `Toast`, `EdgePanner`…) przenosimy,
gdy pierwszy moduł ich potrzebuje.

## (a) Cel
Jedno źródło kontrolek; moduły nie tworzą lokalnych kopii.

## (b) Kontrakt
**provides:** układ ekranu — `Page` (ta sama szerokość, nagłówek z akcjami w prawym górnym rogu),
`Card` (sekcja jako karta: ikona, tytuł, akcje sekcji), `CardGrid` (karty w dwóch kolumnach),
`TileGrid`/`Tile`/`TileIcon`/`TileActions` (lista jako kafelki o identycznych wymiarach, akcja kafelka = ołówek i kosz z potwierdzeniem, metadane do dwóch wierszy, `variant="folder"` odróżnia folder od elementu, `TileIcon of={{ kind, id }}` pokazuje własną ikonę elementu, `version={…}` wyróżnia nieopublikowany element i szkic ze zmianami), `IconField` + `ImageCropper` (ikona elementu z obrazu: kadr, powiększenie, obrót, tło, zapis od razu do `/api/icons`), `Alert`, `ToggleList`
(wybór wielu elementów przełącznikami, możliwość zablokowania pozycji); `Button`, `LinkButton`, `ConfirmDialog` (jedyne okno — potwierdzenie
usunięcia), `FormPage` (formularz jako podwidok: Anuluj/Zapisz w nagłówku, pola w karcie), `EmptyState`, `ErrorBoundary`, `PageHeader` (ekran z menu: tytuł
tylko dla czytników; podwidok: `crumbs` + widoczny tytuł), `ProgressIndicator` (`compact`), `LoadingOver` (loader nad treścią odczytywaną od nowa), `InputField`, `TextArea`, `ChoiceList`,
`Segmented` (wybór opcji zamiast `<select>`), `Switch`, `TextField` (zapis po wyjściu z pola/Enter; `rows` > 1 — wielowierszowe),
`RelatedList` (powiązane encje jako linki w osobnej karcie); wspólna klasa `.link` (`index.css`) dla odnośników między elementami: tekst + cienka linia, akcent na najechaniu; `FormPage` może wyświetlić drugorzędną treść pod formularzem przez `below`,
`HtmlEditor`/`HtmlView` (treść dla ludzi w HTML, zdjęcia jako `data:`, np. e-mail), `RichTextField` (WYSIWYG dla tekstów czytanych przez AI: wyróżnione sekcje, podsekcje,
listy, formatowanie tekstu i blok kodu; wartość = Markdown, kolory poziomów `--lvl1..3` w `.rich`, `index.css`; Tiptap),
`TextArea` bez `mono` to ten sam edytor (`mono` dla JSON, kluczy i list „po jednym w wierszu”)
(`modules/design_system/index.ts`). **requires:** `shared/cn`, `shared/i18n`.

## (c) Jak działa
1. Kolory wyłącznie z tokenów `index.css` (kontrast pilnuje `src/test/contrast.test.ts`).
2. Dostępność: role i etykiety (`Switch` = `role="switch"` + `<label>`; `Card` = region nazwany tytułem).
3. Jeden układ każdego ekranu (AGENT-COMMON §7): `Page` → akcje w nagłówku (główna najbardziej z prawej) →
   treść jako `TileGrid` (lista), `CardGrid` z `Card` (szczegóły, ustawienia) albo `FormPage` (formularz).

- Biblioteka zdjęć: `ImageView` (render z kadrem), `ImagePicker` (okno biblioteki), `ImageEditor` (kadr przez przeciąganie i klawiaturę, szerokość), `ImageSetupField` (picker + edytor dla kreatorów). Czysta geometria kadru w `imageCrop.ts`.

## (d) Granice — czego moduł NIE robi
- Nie woła API i nie zna logiki modułów.

## (e) Kryteria akceptacji i testy
- [x] kontrast tokenów WCAG AA; brak poziomego przewijania (testy w `src/test`)
- Komenda: `cd frontend && npx vitest run src/test`

**Filtry:** każdy filtr, szukanie i litera listy to `useFilterState(nazwa, domyślna)` z `@/shared/filterState`, nie `useState` (zostają po powrocie na ekran).

**Listy (widoki, kolumny, strony):** `SavedViewsMenu` w wierszu `FilterBar` (`extra`), `ColumnsMenu` w widoku tabeli (`columns` w `TileGrid` i `FilterBar`, wartości w `Tile cells`), `FolderView` z `fetchPage` i `filters` dla list stronicowanych na serwerze (`ListFilter`, `EntityFilter`, `yesNoFilter`).

**Wygląd i wybór w filtrach:** w panelu każdy filtr to `FilterRow` (nazwa po lewej, kontrolka obok). Filtr po liście wartości pozwala wybrać kilka: `MultiSegmented`, `MultiChoiceField`, `EntitiesFilter`; wartość to jeden napis „a|b” (`@/shared/filterValues`, w API `listing.picked`), w `useAssistantList` z `multi: true`. Jeden z kilku (Tak/Nie, zakres, okres): `Segmented chips`.

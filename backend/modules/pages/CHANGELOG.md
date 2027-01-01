# Changelog: pages (A23)

## 0.33.0 (2027-01-01)
- Styl graficzny stron: element „Style” ma `system_off` i `look`, `GET /api/pages/{id}/style` i widok gościa oddają `look` (z ustawienia `ui.page_style`), podgląd oddaje `system_look`.

## 0.32.0 (2027-01-01)
- Liczniki, wykresy i wartości filtrów obiektu zewnętrznego liczy jego system, bez pobierania rekordów.

## 0.31.0 (2026-12-31)
- Koniec podstron: znikają `parent_id`, `in_menu` i dziedziczenie stylu (`style_inherit`), migracja 0150. Menu między stronami robi się klockiem `navbar`.
- `GET /api/pages/{id}/nav` oddaje już tylko `targets`. Pliki eksportu sprzed tej wersji nadal się wczytują.

## 0.30.0 (2026-12-31)
- `_guest` to id gościa z katalogu gości, nie id rekordu.

## 0.29.0 (2026-12-31)
- Komponent `addon`: klocek dodatku (`addon_id`, `block`, `item_id`), trasy `/pages/addon-blocks…` i `…/components/{cid}/block`, także dla gości po zgodzie właściciela. Eksport strony nie niesie wskazanego elementu.

## 0.28.1 (2026-12-30)
- Brak klucza do adresu linku publicznego nie psuje listy usług wyzwalających (`path_of` daje pusty adres).

## 0.28.0 (2026-12-30)
- `preview_routes`: trasy odczytu dla gości na publikacji „na niby”, dla podglądu właściciela. Zgoda może oznaczyć treść jako schowaną (`hidden`).

## 0.27.0 (2026-12-30)
- Link „tylko dla zalogowanych”: z sesją odpowiedź to `internal_page` (zalogowany ogląda stronę w XBPM według swoich uprawnień), trasy danych publicznego API zwracają `pages.internal`. Wybór elementów dotyczy wtedy tylko tabletów.

## 0.26.0 (2026-12-29)
- Strona publiczna „Gość z kodem” (`guest_required`, migracja `0142`): trasy `…/guest/code|login|logout`, port `PageGuests`, ekran z kodem także w paczce i na tablecie.
- Parametry `_guest` i `_guest_email` w filtrach i `prefill`: rekord i adres zalogowanego gościa wstawia serwer, bez gościa element nic nie pokazuje.

## 0.25.1 (2026-12-29)
- Alfabet, skrót i zapis kodów jednorazowych przeniesione do `app/core/codes.py` (wspólne z gośćmi). Bez zmian w działaniu.

## 0.25.0 (2026-12-29)

- Link publiczny, ramka, paczka i urządzenia są obsługiwane przez usługę wyzwalającą „Strona” (`triggers`), trasy zniknęły z `/api/pages/{id}`. Publikacja dalej jest jedynym źródłem prawdy, linki i tokeny urządzeń działają bez zmian.
- Usunięcie strony usuwa też jej usługę (`DELETE_HOOKS`). Usunięte `GET /{id}/share-targets` (użytkowników wybiera się w oknie z `sharing`).

## 0.24.0 (2026-12-29)

- Klocki strony WWW: `navbar`, `hero`, `cards`, `faq`, `footer` z pozycjami (`items`) i punktami (`points`). Sekcja i klocki mają tło, odstępy, wyrównanie, szerokość treści i kotwicę. Limit komponentów 60.
- Linki tylko: kotwica, `page:<id>`, `http(s)`, `mailto:`, `tel:`. Link do strony nieudostępnionej gościom jest usuwany, na kiosku usuwane są też linki zewnętrzne.
- Gość: nowe klocki są częścią zgody (adresy i zdjęcia, teksty jako kosmetyka), zdjęcia przez `/{token}/pages/{page_id}/images/{image_id}` (tylko użyte w pokazanych komponentach), most przepuszcza tę trasę.
- Eksport niesie zdjęcia (base64) i linki do stron po nazwie, import je odtwarza.

## 0.23.0 (2026-12-29)

- Paczka na zewnętrzny serwer: CORS tylko dla publicznych tras stron (także `/api/bridge/…`), tylko dla adresów z listy włączonej publikacji, bez ciasteczek (`cors.py`). Zdjęcia i filmy takiej strony mają `Cross-Origin-Resource-Policy: cross-origin`.
- `GET /pages/{id}/public` podaje też `bridge_url`.

## 0.22.0 (2026-12-29)

- Kiosk i urządzenia (tabele `page_kiosks`, `page_devices`, migracja 0136): tablet łączy się jednorazowym kodem (15 minut, limit prób) wymienianym na token w ciasteczku `HttpOnly`, widzi dokładnie zgodę publiczną strony (także przy wyłączonym linku), odwołanie działa od następnego żądania, audyt `page.device_*` i `page.public_write` z nazwą urządzenia.
- Aplikacja strony `/kiosk/<slug>/`: manifest i ikona na stronę.

## 0.21.1 (2026-12-29)

- Przegląd bezpieczeństwa stron publicznych: nowy tekst, grafika i przycisk też wymagają zgody (istniejące udostępnienie trzeba zapisać jeszcze raz), przestawienie pól obiektu z odwołania cofa zgodę, gość nie dostaje opisu strony, nazw przebiegów z blokad ani błędów pól spoza formularza.

## 0.21.0 (2026-12-29)

- Strony publiczne: `/public/page/<token>` (tabela `page_publications`, migracja 0135). Właściciel zatwierdza, co widzi gość (strony, elementy w obecnej postaci, osobno dodawanie, zmiana, przenoszenie, szczegóły).
- Publiczne API `/api/public-pages/…` i przez most: puste listy pól nie znaczą „wszystkie”, pola poufne nigdy, rekord z linku tylko gdy strona sama go pokazuje, filtr po rekordzie bez rekordu nie pokazuje nic, limity i audyt `page.public_write`.
- Osadzanie w ramce: lista stron (`frame-ancestors`). Czat i przycisk z procesem są na stronie publicznej zablokowane.

## 0.20.0 (2026-12-29)

- Komponent `style` (tylko w edytorze): `css` i `style_inherit`. Serwer czyści CSS parserem (`style.py`, tinycss2) przy zapisie i przy oddawaniu, selektory zawęża do kontenera strony. Podstrona dziedziczy opublikowane style rodzica.
- Agent od stylów (`style_ai.py`): wykonawca, model i wysiłek w Ustawieniach (Modele AI). API `GET …/{id}/style`, `POST /style/preview`, `POST /style/generate`.
- Zależność `tinycss2`.

## 0.18.0 (2026-12-29)

- Komponenty `gallery` (siatka, rzędy kategorii, slajdy, zdjęcia i filmy), `calendar` (wolne terminy, tydzień i dzień) i `kanban` (przenoszenie kart zapisuje rekord).
- Formularz: `prefill` wypełnia pola wartościami ze strony (`_record`, `_start`, `_end`, filtr) i nie pozwala ich zmienić.
- API: `…/components/{cid}/data?column=`, `PUT …/cards/{rid}`, `GET …/media/{rid}` (z zakresami).

## 0.15.0 — 2026-12-26
- Konflikt zapisu: odpowiedzi mają `revision`, a `PUT …?base=` z nieaktualnej wersji kończy się `409 pages.stale` (ta sama treść i zapis bez `base` przechodzą, `app/core/revision.py`).

## 0.16.0 (2026-12-29)

- Komponent `form`: własny układ `sections` (kolumny, grafiki, etykiety i podpowiedzi pól). Odczyt formularza nie oddaje `ref_options`, rekordy pola „Odwołanie” dają strony `GET …/form/refs/{pole}`.
- Okno wyboru rekordu w formularzu szuka i stronicuje w bazie (bez czytania wszystkich rekordów).
- Formularz w trybie nowego rekordu nie ma filtrów: zapis strony je usuwa.
- Komponenty rekordu, osi czasu i formularz edycji bez wskazanego układu biorą układ obiektu pasujący warunkiem do rekordu.

## 0.14.0 — 2026-12-21
- Komponent `chat` (Chat z agentem): `agent_id`, `greeting`, `height`, `show_history`. API `GET/POST …/components/{cid}/chat`, `GET …/chat/{conv}`, `POST …/chat/{conv}/messages`, `POST …/chat/{conv}/stop`: rozmowa oglądającego z agentem dzięki udostępnieniu strony (bez `agent.run`). Agenta musi widzieć zapisujący stronę.
- Komponent `form` (Formularz): `form_mode` create|edit, pola z `columns` albo `layout`, rekord z filtra strony (`param`, `key_field`) albo wybrany w oknie, `submit_label`, `success_text`. API `GET …/form`, `GET …/form/records`, `POST …/form`, `PUT …/form/{rid}` (walidacja i audyt modułu obiektów, edycja tylko rekordu spełniającego filtr komponentu).
- Pole `layout` (record, form, timeline): nazwany układ rekordu obiektu, pusty = domyślny układ obiektu, gdy nie wybrano pól.
- Plik strony wskazuje agenta czatu nazwą (`agent_name`).

## 0.13.0 — 2026-12-21
- Komponent `timeline` (Oś czasu): `start_field`, `end_field`, `color_field`, `scale` auto|day|week|month|quarter|year, `orientation` horizontal|vertical, `show_now`, `box` (`[{key, label, show_label}]`), `detail_columns`. Dane przyjmują okno `window_from` i `window_to`.
- `GET /api/pages/{id}/components/{cid}/records/{rid}`: pełny rekord osi czasu tylko do odczytu (filtr komponentu, bez pól poufnych, gdy `detail_columns` puste), odczyt w audycie.

## 0.12.0 — 2026-12-21
- Komponent `clock` (Zegar): `clock_style` digital|analog|text, `timezone`, `hour12`, `seconds`, `show_date`.
- Wykres: rodzaje `column`, `area`, `donut`, serie z `series_by`, `stack`, `date_unit`, `order`, `top` z `others`, `skip_empty`, `cumulative`, `palette`, `legend`, `show_values`, `grid`, `x_title`, `y_title`, `target`, `target_label`. Dane wykresu mają `series`.
- Karta wartości i wykres: `number_format`, `prefix`, `suffix`.

## 0.11.0 — 2026-12-15
- Komponent `image` (Grafika): `image_id`, `crop`, `width`.

## 0.10.0 — 2026-11-30
- Tabela: `paginate` i parametr `offset` w danych komponentu (strony po `limit` wierszy).
- Filtr strony: `columns` to kolejne pola z wartościami do wyboru (obok `field`).

## 0.9.0 — 2026-11-30
- Dane komponentu `record` mają `sections` (`[{title, columns, keys}]`) według układu obiektu.

## 0.8.0 — 2026-11-26
- `Component.filters` to drzewo filtra (`FilterGroup`), warunek z `param:` bez wartości wypada z drzewa. Dawna lista z `group` wczytuje się bez zmiany znaczenia.

## Foldery — 2026-11-25
- Strony w folderach (`folder_scope` `pages`, migracja `0045`): `folder_id` w odpowiedzi i `PATCH /api/pages/{id}/meta`.

## 0.7.0 — 2026-11-25
- `Related.run_field`, `retry_field`, `retry_value`: wiersz niesie `_run` i `_retry`, a UI pokazuje linki „Przebieg”, „Wyniki” i przycisk „Ponów” z potwierdzeniem.

## 0.6.0 — 2026-11-25
- `Related.result_field`: wartość pola powiązanego rekordu trafia do wiersza jako `_result` i otwiera wyniki zadań.

## 0.5.1 — 2026-11-25
- Eksport `import_page` w API modułu (używa go `transfer`).

## 0.4.0 — 2026-11-24
- Szkic i publikacja: oglądający i dane komponentów dostają `published_components`, edytor szkic (`?draft=true`). Nieopublikowana strona jest ukryta przed oglądającymi. Endpointy `publish`, `versions/{n}/restore`, `discard-draft` (migracja `0040`).

## 0.5.0 — 2026-11-24
- `Component.column` (0 do 3): komponent stoi w kolumnie sekcji, komponenty jednej kolumny układają się w dół w kolejności listy. Pozwala mieć pustą lewą kolumnę i komponent tylko w prawej.

## 0.4.0 — 2026-11-24
- Pola wyboru pokazują etykiety opcji (tabela, rekord, wykres), filtr strony zwraca `labels` obok kluczy i filtruje po kluczu.

## 0.3.0 — 2026-11-24
- Komponent „section”: liczba kolumn (1 do 4) dla kolejnych komponentów. Każdy komponent wypełnia swoją kolumnę, `size` zostaje tylko dla starych stron i jest ignorowane.

## 0.2.0 — 2026-11-24
- Eksport i import strony (`abpm.page/1`, obiekty po kluczu), szablon `POST /pages/templates/customer-360` (obiekty Klient i Zamówienie klienta oraz strona).

## 0.1.0
- Strony z komponentów (tabela, karta wartości, wykres słupkowy/liniowy/kołowy, rekord z powiązanymi obiektami, filtr strony, Markdown), wersje, audyt `page.*`.
- Dane komponentów liczone na serwerze, dostęp: autor, `object.manage` albo udostępnienie użytkownikowi lub roli (brak dostępu = 404).

- Filtry komponentów z grupami LUB (`group`), usunięty szablon Customer 360 (`POST /pages/templates/customer-360`).

## 0.17.0 (2026-12-29)

- Komponent `button`: otwiera stronę (z parametrami), adres http albo https, uruchamia proces (`…/components/{cid}/process`, tylko z opublikowanej wersji strony, audyt `page.run_process`).
- `open_page_id` w tabeli, osi czasu, karcie rekordu i wartości. Parametr `_record` (rekord z linku) w rekordzie, formularzu i filtrach.
- Podstrony: `parent_id`, `in_menu` (migracja 0132), `GET /api/pages/{id}/nav`. Eksport i import przenoszą strony i procesy po nazwie (`link_imported`).

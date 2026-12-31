# A23: pages (strony)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · decyzje: [ADR-002](../../../docs/adr/ADR-002-baza-obiektow.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Użytkownik składa stronę (jak Flexi Page) z komponentów pokazujących rekordy obiektów i udostępnia ją konkretnym osobom.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A22, core.

## (c) Jak działa
1. `PageSpec.components`: układ w dół, `size` full albo half. Typy: `table`, `kpi`, `chart`, `record`, `filter`, `markdown`, `style` (wygląd, niżej), `clock` (zegar bez obiektu, liczony w przeglądarce), `timeline`, `chat`, `form`, `button`.
   Wykres: serie z `series_by`, stos, top N z grupą `__other__`, suma narastająca, grupowanie dat (`date_unit`).
2. Filtr strony ustawia parametr, a filtry komponentów odwołują się do niego wartością `param:<nazwa>`.
3. `component_data` liczy agregacje (liczba, suma, średnia, min, max) na serwerze i zwraca tylko pola wskazane w konfiguracji.
4. Dostęp: autor, `object.manage` albo `PageShare` (użytkownik lub rola). Brak dostępu daje 404.

- Komponent `timeline` (Oś czasu): rekordy z datą początku (i końca) w oknie `window_from`/`window_to`, box z polami `box`,
  kolor według `color_field`. Kliknięcie boxa otwiera `…/records/{rid}` (tylko odczyt, rekord musi spełniać filtr komponentu).
- Komponent `chat` (Chat z agentem, `page_chat.py`): rozmowa oglądającego z agentem `agent_id` przez
  `…/components/{cid}/chat`. Dostęp daje udostępnienie strony (bez `agent.run`), rozmowa ma `page_id` i `page_component`
  (A11) i nie pojawia się w zwykłym czacie agenta. Agenta przy zapisie strony musi widzieć zapisujący.
- Komponent `addon` (klocek dodatku, `addon_blocks.py`): `addon_id`, `block`, `item_id`. Dostawcę ustawia A42
  (`ADDON_BLOCKS`). Nowo wskazany element musi móc pokazać zapisujący, wcześniej wskazany zostaje. Otwarcie
  `…/components/{cid}/block` daje token publicznej strony dodatku. Gość potrzebuje zgody właściciela strony.
- Komponent `form` (Formularz, `record_form.py`): `form_mode` create albo edit, pola z `layout` albo `columns` (puste =
  wszystkie poza poufnymi, przy tworzeniu dochodzą wymagane). Rekord do edycji z filtra strony (`param`, `key_field`) albo
  z okna wyboru (`…/form/records`), musi spełniać filtr komponentu. Zapis przez `objects.records` (walidacja, audyt).
- `sections` (form): własny układ z etykietami i podpowiedziami, ma pierwszeństwo przed `layout` i `columns`. Edytor na
  podwidoku `?element=` (`FormDesigner`). Teksty: `page:<id>:c:<cid>:f:<klucz>:label|help`, `:s:<nr>:title`, `:submit`, `:success`.
- `layout` (record, form, timeline): nazwany układ rekordu obiektu (`objects.layout_sections`), pusty = domyślny układ,
  gdy nie wybrano pól (`data.laid_out`).
- Komponent `button` (`actions.py`): `action` = strona, adres (`web_url`: tylko http i https) albo proces. Proces i mapowanie
  `process_inputs` idą z opublikowanej wersji strony. Udostępnienie strony daje prawo uruchomienia, audyt `page.run_process`.
- Nawigacja: `open_page_id`, parametr `_record`, linki `page:<id>` w klockach, `service.link_targets`. Podstron nie ma: menu
  między stronami to `navbar`. Każda strona wymaga własnego udostępnienia.
- Klocki strony WWW (`navbar`, `hero`, `cards`, `faq`, `footer`): treść w `items` i `points`, linki sprawdza `safe_link`.
  Strona z menu, banerem albo stopką jest wyświetlana bez ramki aplikacji. Ogólne: żadnych treści konkretnej strony w kodzie.
- Komponent `image` (Grafika): zdjęcie z biblioteki, kadr i szerokość, bez obiektu i bez danych z serwera.

- Komponenty aplikacyjne (`apps.py`): `gallery` (strony, rzędy kategorii po 8, pliki przez `…/media/{rid}` z zakresami),
  `calendar` (okno najwyżej 42 dni i 500 wpisów, kolizje pilnuje `objects/booking.py`), `kanban` (kolumny z opcji pola,
  `PUT …/cards/{rid}` zapisuje przez `objects.update_record`). Dostęp do plików i kart tylko przez stronę i filtr komponentu.

- Komponent `style` (`style.py`, `style_ai.py`): najwyżej jeden na stronie, niewidoczny na gotowej stronie (`to_view` go nie
  oddaje). CSS wyłącznie przez `style.clean` (lista dozwolonych reguł, właściwości i funkcji), oddawany przez
  `service.page_css` z zawężeniem do `[data-xpage="<id>"]` i stylami rodziców. Nowe klasy `xp-*` na elementach strony
  dopisz też w `style_ai.SYSTEM` i w opisie `builder_set_page_style`.

- Pomocnik w edytorze strony mieszka w `builder/page_helper.py` (tam granice i prompt), edytor w `PageHelper.tsx`.

## (d) Granice
- Rekordy zapisuje tylko komponent `form` przez API A22 (walidacja i audyt modułu obiektów). Edycja stron wymaga `object.manage`.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/pages`

## Działania wierszy
`Related.result_field`, `run_field`, `retry_field`, `retry_value`: linki Wyniki i Przebieg oraz przycisk Ponów.

## Link publiczny

Ten moduł trzyma publikację i urządzenia (`publication.py`, `devices.py`), a trasy dla właściciela są w `triggers`
(usługa „Strona”, `page_routes.py`). Drugiego źródła prawdy nie ma. Usunięcie strony woła `DELETE_HOOKS`.

## Paczka na zewnętrzny serwer

- `cors.py`: zgoda CORS wyłącznie dla publicznych tras i adresów z `publication.origins`. Nowa trasa publiczna
  potrzebna paczce musi być też w `bridge/` (z `OPTIONS`) i mieścić się w `METHODS`.
- ZIP składa przeglądarka (`frontend/src/modules/pages/packageZip.ts`) z `/page-package/` (build
  `vite.package.config.ts`), bo w Dockerze API nie ma plików interfejsu. Paczka ma tylko token linku publicznego.

## Kiosk i urządzenia

- `devices.py` + `public_api.kiosk_router`: trasy gościa powtórzone pod `/api/kiosk/<slug>` z tokenem urządzenia
  (ciasteczko `xbpm_kiosk`, `Path=/api/kiosk/<slug>`). Nowa trasa publiczna trafia tam sama, więc jej granice muszą
  być dobre także dla tabletu. Token daje tylko to, co `publication.shown_pages`. Dodawanie i odwoływanie tylko
  w usłudze „Strona” (`object.manage` i prawo edycji usługi), nigdy przez narzędzia agentów.

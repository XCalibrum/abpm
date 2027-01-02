# SPDX-License-Identifier: LicenseRef-ABPM
"""Samoopis formatu zasobów dla agenta: JSON Schema + krótki przykład (``builder_get_schema``)."""

from __future__ import annotations

from typing import Any

from app.core.errors import DomainError
from modules import agents, form_library, forms, guides, objects, pages, processes, services

#: opis wyrażenia filtra rekordów (kroki procesu, komponenty stron, builder_query_records)
FILTER_TREE = (
    'Filtr to drzewo {"op": "and"|"or", "items": [warunek albo grupa]}, warunek {field, op, value}, '
    "op warunku: eq, ne, gt, gte, lt, lte, contains, do 4 poziomów grup i 50 warunków, np. "
    '(A LUB B) I C = {"op":"and","items":[{"op":"or","items":[A,B]},C]}. '
    'Stara płaska lista z "group" (ta sama liczba > 0 to LUB) też jest przyjmowana.'
)

SCHEMA_KINDS = (
    "agent",
    "process",
    "form",
    "form_template",
    "guide",
    "service_operation",
    "object",
    "page",
    "mcp",
    "repair",
)

_EXAMPLES: dict[str, dict[str, Any]] = {
    "guide": {
        "name": "Pierwszy agent",
        "description": "Krok po kroku od agenta do rozmowy z nim.",
        "visibility": "private",
        "steps": [
            {
                "kind": "create",
                "title": "Utwórz agenta",
                "text": "Dodaj agenta z rolą analityka.",
                "menu": "agents",
            },
            {
                "kind": "verify",
                "title": "Sprawdź skille agenta",
                "text": "Otwórz agenta i zobacz, czy ma potrzebne skille.",
                "menu": "agents",
                "item_id": "<id agenta z builder_list_agents>",
            },
            {
                "kind": "talk",
                "title": "Zapytaj agenta",
                "text": "Poproś o opis procesu.",
                "agent_id": "<id agenta>",
                "prompt": "Opisz proces [nazwa procesu] i wskaż ryzyka",
            },
            {
                "kind": "present",
                "title": "Ustawienia poczty",
                "text": "<p>Tu ustawisz wysyłkę e-mail.</p>",
                "route": "/settings",
            },
        ],
        "uwaga": "Krok present (Prezentuj): po wejściu w krok XBPM przechodzi na wskazany ekran, a maskotka w lewym "
        "dolnym rogu pokazuje dymek z tekstem (HTML z edytora) i zostaje, aż użytkownik go zamknie. Ekran to menu "
        "(opcjonalnie z item_id elementu: otwiera się lista bez zapamiętanych filtrów, a element jest na niej "
        "podświetlony) albo route, np. /settings, /runs, /config/users. text jest obowiązkowy. "
        "menu to klucz pozycji menu: processes, agents, forms, skills, knowledge, services, credentials, mcp, "
        "triggers, pages, objects. Fragmenty w [nawiasach] w prompt użytkownik uzupełnia w czacie.",
    },
    "agent": {
        "name": "Analityk kursów",
        "role": "Analityk",
        "goal": "Pobierz kursy walut i przygotuj podsumowanie.",
        "skills": ["<id skilla z builder_create_skill>"],
        "sub_agents": [
            {"agent_id": "<id innego agenta>", "hint": "Kiedy zlecać temu agentowi zadania"}
        ],
        "uwaga": "Agent ma tylko skille. Narzędzia usług, serwery MCP i wiedzę dodajesz do skilla (builder_create_skill), "
        "a skill do agenta przez pole skills. Narzędzia wbudowane (builtin_tools) i Dane z XBPM (abpm_data) też należą do skilla. "
        "Pola tools, mcp_servers, knowledge, builtin_tools, builder i abpm_data na agencie są odrzucane. "
        "Pole sub_agents (do 10) pozwala agentowi zlecać zadania innym agentom z katalogu. Agent nie może być swoim sub-agentem ani tworzyć cyklu. "
        "Pole desktop (true/false) to „Dostępny w aplikacji desktop”: rozmowa z agentem w aplikacji XBPM na pulpicie, "
        "gdy administrator włączył też tę funkcję. Pole mobile (true/false) to „Dostępny w aplikacji mobilnej” (telefon). "
        "Same przełączniki zmienia builder_set_agent_desktop.",
    },
    "form": {
        "read_only": True,
        "sections": [
            {
                "title": "",
                "columns": 2,
                "fields": [
                    {
                        "label": "Kursy walut",
                        "type": "table",
                        "source": "step",
                        "step": "<id kroku agenta>",
                        "part": "table",
                        "select": "none",
                        "editable": False,
                        "columns": [
                            {"label": "Waluta", "width": "narrow"},
                            {"label": "Kurs", "format": "number", "align": "right"},
                            {"label": "Stan", "format": "badge"},
                        ],
                        "striped": True,
                        "compact": False,
                    },
                    {
                        "label": "Podsumowanie",
                        "type": "textarea",
                        "source": "step",
                        "step": "<id kroku agenta>",
                        "part": "summary",
                        "editable": False,
                    },
                ],
            }
        ],
        "kolumny": "Kolumna ma align (left|center|right), format (text|number|date|link|badge) i width (narrow|auto|wide). "
        'Tabela ma show_header, striped i compact. Tabela o stałej zawartości: source="const", columns z key '
        "oraz rows (lista obiektów, po jednym na wiersz, klucze = klucze kolumn).",
        "sekcje": "Sekcja formularza ma title, columns (1 do 4), halign (left|center|right) i valign (top|middle|bottom): ułożenie elementów w komórkach sekcji (domyślnie lewo i góra).",
        "pola": "Liczba: min, max, step_by, unit. Data: date_format (date|datetime|time), min_date, max_date w tym formacie. "
        "Tekst i tekst wielolinijkowy: max_length, pattern (wyrażenie regularne). Wybór jednej i wielu opcji: options to lista "
        '{"label": "Wysoki"}. Klucz (wartość w wyniku) powstaje ze sluga etykiety: małe litery bez polskich znaków, '
        '"_" zamiast spacji, np. „Duży klient” daje duzy_klient, powtórzenie dostaje _2. Klucz jest stały po zapisaniu '
        '(zmiana etykiety go nie zmienia), można też podać "key". Zmiana albo usunięcie klucza opcji z danymi sprawia, '
        "że wcześniejsze przebiegi pokażą sam klucz. "
        'Stała wartość wyboru to klucz opcji (dla multi klucze po przecinku). Przykład: {"label": "Priorytet", "type": "choice", '
        '"options": [{"label": "Wysoki"}, {"label": "Niski"}]}. Źródło wartości: manual, step, const, system albo ai=true '
        "z prompt (wskazówka do 1000 znaków). W formularzu read_only=true każde pole musi mieć źródło "
        "(step, input, const, system albo ai=true), bo człowiek niczego nie wpisze. Pole manual to problem walidacji.",
        "grafika": 'Element type=image (Grafika) pokazuje zdjęcie z biblioteki: image_id (id z builder_add_image albo builder_list_images), crop {x, y, w, h} jako ułamki oryginału od 0 do 1 (np. {"x": 0.25, "y": 0.25, "w": 0.25, "h": 0.25} to środkowa ćwiartka, bez crop całe zdjęcie), width w px (0 = pełna szerokość), label to opis alternatywny. Nie przyjmuje wartości.',
        "ai_mode": "Pole z ai=true ma tryb ai_mode: pick (AI wybiera źródło z procesu) albo generate (AI tworzy dane według prompt, dla stałych danych i tabel).",
        "uwaga": "Formularz trafia do kroku „review” (Podgląd) z allow_reject=false. "
        "Człowiek zobaczy go w Zadaniach, a po zatwierdzeniu w Wynikach zadań.",
    },
    "object": {
        "name": "Klient",
        "description": "Karta klienta",
        "fields": [
            {"label": "Nazwa firmy", "type": "text", "required": True, "unique": True},
            {"label": "Obrót", "type": "number", "filterable": True},
            {
                "label": "Segment",
                "type": "choice",
                "options": [{"label": "Duży klient"}, {"label": "Średni"}, {"label": "Mały"}],
            },
        ],
        "uwaga": "Typy pól: text, textarea, number, date, boolean, choice, multi, reference (odwołanie do rekordu innego obiektu, wymaga ref_object z id obiektu docelowego, wartość rekordu to id rekordu), file (plik z typem zawartości, np. obraz pokazywany jako podgląd; wartość to "
        'opis pliku z wyniku usługi {"$file": {"id": …}} albo samo id pliku, w kroku zapisu wskaż pole body wyniku usługi). '
        'Usługa zwracająca obraz, PDF lub inny plik daje w wyniku body = {"$file": {id, name, content_type, size}}. Klucz pola powstaje z etykiety '
        "i jest stały. Opcje wyboru podajesz jako etykiety, a klucz opcji (zapisywana wartość) powstaje z etykiety. Przy aktualizacji zachowaj klucze istniejących pól.",
        "daty_i_rezerwacje": "Pole date może mieć date_format: date (domyślnie), datetime (data z godziną, wartość "
        "RRRR-MM-DDTGG:MM, np. początek wizyty) albo time. Rodzaju daty istniejącego pola nie zmienisz. Rezerwacje bez "
        'nakładania: spec.booking = {start_field: "od", end_field: "do", resource_field: "lekarz", free_field: '
        '"status", free_values: ["odwołana"]}. Serwer odrzuca wtedy zapis na zajęty termin z każdego źródła. Pominięte '
        "booking = bez zmiany, {start_field: ''} wyłącza. Reguła działa po publikacji obiektu z tymi polami.",
        "listy_wyboru": 'Przejścia wartości pola choice: transitions: {edges: [{source: "Nowe", target: "W toku"}], '
        'start: ["Nowe"]}. Serwer pozwala zmienić wartość tylko po strzałce, a nowy rekord zaczyna od start (puste = dowolnie). '
        'Lista zależna: na polu zależnym controlled_by: "kraj" (klucz pola choice) i dependency: {"Polska": ["Warszawa", "Kraków"]}. '
        "Można łańcuchowo. Wartości podajesz jako etykiety albo klucze opcji.",
        "typ_obiektu": 'Typy rekordów to jedno pole systemowe: {label: "Typ obiektu", type: "choice", '
        'record_type: true, options: [{label: "Firma"}, {label: "Osoba"}], type_values: {"Firma": {"segment": ["Duży klient"]}}}. '
        "Przy required: true pole default_type wskazuje typ nowego rekordu (domyślnie pierwszy). "
        "Pole listy bez wpisu dla typu pokazuje wszystkie wartości. Przejścia, listy zależne i typy działają po publikacji.",
        "reguly_walidacji": 'Zamiast formula można dać when: {op: "and"|"or", items: [{field, op: eq|ne|gt|gte|lt|lte|contains|empty|filled, value}, grupy]} '
        "(tak buduje ją człowiek na ekranie, formula jest do rzeczy, których warunki nie wyrażą). "
        'rules = lista {name, formula, message, field, active}, np. [{name: "Obrót", formula: "obrot < 0", '
        'message: "Obrót nie może być ujemny.", field: "obrot"}]. formula to warunek BŁĘDU: gdy jest prawdziwa, rekord się nie '
        "zapisuje z komunikatem message. Działają od razu, bez publikacji. Tłumaczenia komunikatu wpisuje człowiek przy regule, a "
        "builder_ui_languages z ref object:<id>:rule:<key> je pokazuje. Pominięte rules = bez zmiany, [] usuwa reguły.",
        "obiekt_zewnetrzny": "Rekordy mogą zostać w bazie albo innym systemie usługi z builder_list_connectors: external {service_id, "
        "resource (tabela z builder_list_tables) albo source query i query, key: [kolumny klucza]}. Pola z column weź z "
        "builder_preview_external. Typy: text, textarea, number, date, boolean, choice, reference. Bez unique, filterable, rezerwacji, "
        "typów obiektu i wyzwalaczy rekordów, ale changed_field (pole daty zmiany) zakłada usługę wyzwalającą „Rekord zewnętrzny” "
        "(builder_set_record_interval ustawia jej odstęp). Strony, procesy i formularze używają go jak zwykłego obiektu. Domyślnie tylko odczyt, "
        "allow_create, allow_update i allow_delete włączaj tylko na prośbę człowieka. Źródło po utworzeniu zmienia "
        "builder_set_object_source, a external w builder_update_object jest pomijane.",
        "uklady_rekordu": "layouts = nazwane układy widoku rekordu (wygląd, bez publikacji): lista {name, default, when, sections: "
        '[{title, columns 1 do 4, fields: klucze pól w kolejności}]}, np. [{name: "Krótki", default: true, sections: '
        '[{title: "Firma", columns: 2, fields: ["nazwa_firmy", "obrot"]}]}]. Klucz układu (key) powstaje z nazwy i jest stały. '
        'when (opcjonalne) to warunek, kiedy układ się pojawia, np. {op: "and", items: [{field: "priorytet", op: "gt", '
        "value: 5}]}. Układy sprawdzane są po kolei, pierwszy pasujący wygrywa. "
        "Domyślny układ (gdy żaden warunek nie pasuje) zastępuje układ z pól w formularzu rekordu i na stronach. Komponenty stron record, form i timeline "
        "wskazują układ polem layout. Pominięte layouts = bez zmiany, [] usuwa układy.",
        "widoki_list": "Widoki listy rekordów zapisuje builder_save_view po publikacji obiektu, np. spec "
        '{name: "Duzi klienci", columns: ["nazwa_firmy", "obrot"], filters: {op: "and", items: [{field: "obrot", '
        'op: "gte", value: 1000}]}, run_action: true}. Użytkownik wybiera widok na ekranie danych obiektu.',
        "listy_powiazane": "Listy powiązane (rekordy podrzędne na widoku rekordu nadrzędnego) zapisuje "
        "builder_save_related_list. Obiekt podrzędny musi mieć opublikowane pole „Odwołanie” do obiektu "
        'nadrzędnego, np. spec {name: "Zamówienia", child_object_id: "<id>", field: "klient", columns: '
        '[{field: "numer", link: true}, {field: "kwota"}], run_action: true}.',
        "szybkie_akcje": "Szybkie akcje (menu na widoku rekordu, które uruchamia proces) zapisuje "
        'builder_save_quick_action, np. spec {label: "Wyślij powitanie", description: "Agent pisze list '
        'powitalny", icon: "mail", process_id: "<id>", params: [{key: "klient", source: "record"}, {key: '
        '"firma", source: "field", field: "nazwa_firmy"}, {key: "kanal", source: "value", value: "e-mail"}], '
        'visibility: {op: "and", items: [{field: "status", op: "eq", value: "nowy"}]}}.',
        "wyzwalacze_rekordow": "Wyzwalacze rekordów (proces startuje sam po utworzeniu albo zmianie rekordu) zapisuje "
        'builder_save_record_trigger, np. spec {label: "Powitanie nowego", event: "create", enabled: true, '
        'process_id: "<id>", params: [{key: "klient", source: "record"}], condition: {op: "and", items: '
        '[{field: "status", op: "eq", value: "nowy"}]}, fields: []}. Przy event "update" pole fields zawęża '
        "start do zmiany wskazanych pól.",
    },
    "page": {
        "name": "Raport klientów",
        "components": [
            {
                "id": "szczegoly",
                "type": "button",
                "title": "Szczegóły",
                "action": "page",
                "open_page_id": "<id innej strony, z builder_list_pages>",
                "pass_params": True,
            },
            {
                "id": "wybor",
                "type": "filter",
                "title": "Klient",
                "object_id": "<id obiektu>",
                "param": "klient",
                "field": "nazwa_firmy",
            },
            {
                "id": "liczba",
                "type": "kpi",
                "title": "Klienci",
                "object_id": "<id obiektu>",
                "metric": "count",
                "size": "half",
            },
            {
                "id": "obrot",
                "type": "kpi",
                "title": "Obrót",
                "object_id": "<id obiektu>",
                "metric": "sum",
                "field": "obrot",
                "size": "half",
            },
            {
                "id": "segmenty",
                "type": "chart",
                "title": "Obrót wg segmentu",
                "object_id": "<id obiektu>",
                "chart": "bar",
                "group_by": "segment",
                "metric": "sum",
                "field": "obrot",
                "series_by": "region",
                "stack": "stacked",
                "top": 8,
                "others": True,
                "show_values": True,
                "suffix": " zł",
            },
            {
                "id": "wyglad",
                "type": "style",
                "css": ".xp-card { border-radius: 16px; }",
            },
            {
                "id": "zegar",
                "type": "clock",
                "title": "Warszawa",
                "clock_style": "analog",
                "timezone": "Europe/Warsaw",
            },
            {
                "id": "harmonogram",
                "type": "timeline",
                "title": "Umowy",
                "object_id": "<id obiektu>",
                "start_field": "od",
                "end_field": "do",
                "color_field": "segment",
                "scale": "month",
                "box": [
                    {"key": "nazwa_firmy", "show_label": False},
                    {"key": "obrot", "label": "Kwota"},
                ],
            },
            {
                "id": "pomoc",
                "type": "chat",
                "title": "Zapytaj doradcę",
                "agent_id": "<id agenta>",
                "greeting": "W czym mogę pomóc?",
                "height": 480,
                "show_history": True,
            },
            {
                "id": "nowy_klient",
                "type": "form",
                "title": "Nowy klient",
                "object_id": "<id obiektu>",
                "form_mode": "create",
                "layout": "krotki",
                "submit_label": "Dodaj klienta",
                "success_text": "Dziękujemy, klient zapisany.",
            },
            {
                "id": "lista",
                "type": "table",
                "title": "Najwięksi klienci",
                "object_id": "<id obiektu>",
                "columns": ["nazwa_firmy", "obrot"],
                "sort": "obrot",
                "desc": True,
                "limit": 10,
            },
            {
                "id": "karta",
                "type": "record",
                "title": "Karta klienta",
                "object_id": "<id obiektu>",
                "param": "klient",
                "key_field": "nazwa_firmy",
                "related": [
                    {
                        "object_id": "<id zamówień>",
                        "match_field": "firma",
                        "source_field": "nazwa_firmy",
                    }
                ],
            },
        ],
        "uwaga": "Komponenty układają się w dół, size=half dzieli wiersz z sąsiednim half. Klucze pól to klucze pól "
        "obiektu (builder_get_object). Filtr strony ustawia parametr, a filtr komponentu odwołuje się do niego "
        'wartością "param:<nazwa>". filters komponentu: ' + FILTER_TREE + " "
        "W related można dodać result_field (pole, którego wartość otwiera wyniki zadań rekordu), run_field (pole z id przebiegu, link „Przebieg”) oraz retry_field i retry_value (wiersz o tej wartości ma przycisk „Ponów”, który uruchamia proces jeszcze raz z tymi samymi danymi). Typy: table (columns, sort, desc, limit, paginate=true dzieli wiersze na strony), kpi (metric count|sum|avg|min|max), chart (chart bar=słupki poziome|column=pionowe|line|area|pie|donut, group_by, date_unit none|day|week|month|quarter|year dla dat, "
        "series_by = drugie pole dzielące grupy na serie (nie dla pie i donut), stack none|stacked|percent, order auto|label_asc|label_desc|value_asc|value_desc, "
        "top = tylko N największych grup i others=true zbiera resztę w grupę „Inne”, skip_empty pomija puste, cumulative = suma narastająca, "
        "palette default|cool|warm|mono, legend auto|bottom|right|none, show_values, grid, x_title, y_title, target i target_label = linia celu), "
        "kpi i chart: number_format auto|integer|decimal|compact|percent, prefix i suffix (np. suffix: zł), "
        "timeline (oś czasu z rekordów: start_field = pole daty początku, end_field = opcjonalny koniec, color_field = kolor boxa według wartości pola, scale auto|day|week|month|quarter|year, orientation horizontal|vertical, show_now = wskaźnik bieżącej chwili, box = lista {key, label, show_label} pól boxa w kolejności, detail_columns = pola szczegółów rekordu otwieranych kliknięciem boxa (puste = wszystkie poza poufnymi), limit = najwięcej rekordów, filters jak w innych), "
        "chat (rozmowa oglądającego z agentem: agent_id z builder_list_agents, greeting = powitanie, height = wysokość w px 240 do 1200, show_history = lista wcześniejszych rozmów oglądającego, osoba z udostępnioną stroną rozmawia z agentem bez dostępu do niego poza stroną), "
        "addon (klocek dodatku: addon_id i block, item_id = element dodatku. Rozmowa głosowa z Talkera: "
        "addon_id talker, block conversation, item_id = id rozmowy z narzędzia conversations tego dodatku), "
        "form (edytowalny rekord obiektu: form_mode create = nowy rekord, edit = zmiana rekordu wybranego przez oglądającego w oknie albo wskazanego filtrem strony przez param i key_field, pola z columns albo layout, puste = wszystkie poza poufnymi, przy tworzeniu dochodzą pola wymagane, filters zawęża rekordy do edycji, submit_label, success_text, zapis z walidacją i audytem, "
        "sections = własny układ pól jak w kreatorze: lista {title, columns 1 do 4, halign, valign, fields: [{key, label, help}]}, label pusta = nazwa pola obiektu, wtedy layout i columns są pomijane), "
        "layout (record, form, timeline) = klucz nazwanego układu rekordu obiektu (layouts w builder_get_object), pusty = domyślny układ, gdy columns puste, "
        "clock (zegar bez obiektu: clock_style digital|analog|text, timezone IANA np. Europe/Warsaw albo pusta = strefa oglądającego, hour12, seconds, show_date), record (Customer 360, related), "
        "gallery (kafelki rekordów: media_field = pole plik ze zdjęciem albo filmem, title_field, columns = dodatkowe pola kafelka, "
        "gallery_view grid|rows|slides, przy rows group_by = pole wyboru albo odwołania (rzędy kategorii), autoplay = sekundy zmiany "
        "slajdu, limit = kafelki na stronę albo rząd, open_page_id = strona rekordu po kliknięciu), "
        "calendar (wolne terminy: start_field i end_field = pola dat, najlepiej datetime, calendar_view week|day, day_from, day_to, "
        "slot_minutes 15|30|45|60|90|120, weekdays workdays|all, bookable, box = pola widoczne na zajętym terminie (puste = tylko "
        "„Zajęte”), filters np. lekarz eq param:_record. Wybór terminu ustawia parametry _start i _end na tej stronie albo otwiera "
        "open_page_id. Obiekt powinien mieć booking), "
        "kanban (group_by = pole wyboru ze statusem, title_field, columns = pola karty, movable, limit = karty w kolumnie, open_page_id), "
        "form z prefill = [{field, param}] w trybie create: pola wypełniane z linku (_record), kalendarza (_start, _end) albo "
        "filtra strony i pokazane bez edycji. Rezerwacja: calendar i form z prefill na jednej stronie. "
        "Zwykła strona WWW (wizytówka): gdy strona ma navbar, hero albo footer, gość widzi ją bez ramki XBPM, na całą "
        "szerokość i bez kart wokół elementów. Klocki wizytówki (bez obiektu, treść w polu items, najwyżej 40 pozycji; "
        "zmiana components[].items zastępuje całą listę): navbar (title = nazwa, image_id = logo, items = {title, link, "
        "primary = przycisk}), hero (baner: eyebrow = nadtytuł, title = nagłówek, accent = druga linia w kolorze akcentu, "
        "text = wstęp, items = przyciski {title, link, primary}, points = lista punktów z ptaszkiem, image_id = obraz obok, "
        "align left|center), cards (kafle: items {title, text (opis), points = lista punktów z ptaszkiem, badge = etykietka, value = duża "
        "liczba np. cena, unit, image_id, link, link_label, primary = wyróżniony}, layout_columns = kafle w rzędzie), faq "
        "(items {title = pytanie, text = odpowiedź}), footer (title, image_id, text = hasło, items {title, link, group = "
        "nagłówek kolumny}, note = dopisek na dole, np. prawa autorskie). link to tylko: #kotwica sekcji, page:<id strony>, adres http(s), "
        "mailto: albo tel:. Sekcja ma też: eyebrow, text = wstęp pod nagłówkiem, background "
        "none|soft|accent|dark|gradient|image (przy image ustaw image_id), spacing s|m|l, align left|center, content_width "
        "normal|narrow|full, anchor (małe litery, cel linków #…) i hide_title. "
        "section (nagłówek układu: title i layout_columns 1 do 4, dzieli następne elementy na kolumny aż do kolejnej sekcji, element stoi w kolumnie column od 0), button (title = napis, action page = open_page_id i pass_params, action url = url http lub https i new_tab, action process = process_id z builder_list_processes i process_inputs [{key, param}]), record (param = _record bierze rekord, z którym otwarto stronę, key_field wtedy pomijany), open_page_id działa też w table, timeline, record i kpi (kliknięcie otwiera tę stronę z rekordem). Dalej: filter (param, field, columns = kolejne pola z wartościami do wyboru), markdown (text), image (zdjęcie z biblioteki: image_id z builder_add_image albo builder_list_images, crop {x, y, w, h} jako ułamki oryginału od 0 do 1, width w px, 0 = pełna szerokość). Stronę udostępnia człowiek w UI. Link publiczny dla gości (i ramkę na obcej stronie) włącza tylko człowiek w Usługach wyzwalających: usługa rodzaju „Strona” (link, zgoda na elementy, lista adresów ramki, paczka i urządzenia). Żadne narzędzie jej nie zakłada ani nie włącza, możesz tylko powiedzieć człowiekowi, gdzie to zrobić. Przy dostępie „Gość z kodem” (ustawia człowiek w usłudze „Strona”) warunek filtra eq z wartością param:_guest pokazuje tylko rekordy z id zalogowanego gościa w polu tekstowym (param:_guest_email: jego adres), a prefill = [{field, param: _guest}] przypisuje mu nowy rekord. Bez gościa taki element nic nie pokazuje. Na stronie publicznej element bez wybranych pól (columns, sections, box, detail_columns) jest ukryty, więc zawsze je wskazuj, rekord i edycja działają tylko z param = _record, filtr z parametrem tylko jako warunek eq poza grupą LUB, a chat i przycisk z procesem nie działają. Nowej wersji, nazwy ani strony nadrzędnej strony z linkiem publicznym agent nie zmienia, robi to człowiek. Tak samo przy stronie pokazywanej na tabletach (kiosk, „Urządzenia” w usłudze „Strona”): urządzenia dodaje, łączy kodem i odwołuje tylko człowiek w UI, żadne narzędzie nie wydaje kodów ani tokenów. Tablet widzi to samo co gość linku publicznego, bez przycisków otwierających zewnętrzny adres. Nowy element i po zmianie pól albo filtrów zatwierdzonego elementu goście nie widzą go, dopóki człowiek nie zatwierdzi ponownie.",
    },
    "process": {
        "uwaga": "Kroki object_save i object_read stoją w poolu systemowym. object_save: object_id, record_mode "
        "(create|upsert), record_key (pole unikalne dla upsert) i opcjonalnie record_keys (kolejne pola dopasowania, np. telefon, potem e-mail; pola unikalne albo filtrowalne, pierwszy trafiony aktualizuje), record_map {klucz_pola_obiektu: źródło}, opcjonalnie "
        "record_rows (step:<id> z tabelą agenta, field:<id>.<klucz> z tabelą formularza albo data:<id>.<ścieżka do listy> z kroku service_call lub script, "
        "przy zapytaniu do bazy data:<id>.rows, jeden rekord na wiersz, w record_map row:<kolumna>). Zapytanie, zapis upsert po kluczu i start z harmonogramu "
        "dają podsumowanie odświeżane co jakiś czas, z którego strony czytają szybciej niż z dużej bazy. "
        "Źródła: input:<parametr procesu> albo input:<ścieżka w JSON zdarzenia, np. customer.company.companyNumber> (tylko start ze zdarzenia, tablica jako record_rows: input:customer.orderCase.caseItem, w wierszu row:cardAction albo row:a.b), step:<id kroku>, field:<id kroku>.<klucz pola formularza albo pola obiektu zapisanego krokiem object_save>, "
        "row:<kolumna wiersza>, const:<tekst>. object_read: object_id, record_filters (drzewo filtra jak w stronach, wartość warunku może być źródłem), "
        "record_limit (≤200); wynik kroku to tabela, którą kolejny formularz wiąże jak tabelę z agenta. "
        "Źródło może wskazywać tylko krok, który leży przed krokiem na jakiejś drodze od startu (krok ścieżki błędu widzi "
        "cały główny przebieg). Krok za blokiem albo z innej gałęzi bramki daje uwagę source_unreachable i proces "
        "nie ruszy.",
        "skrypt": "Krok script (pool systemowy) liczy bez agenta i bez tokenów: pole script to kod Starlark (podzbiór "
        "Pythona bez importów, while, plików i sieci) z funkcją def main(data), a script_inputs to nazwa w data → źródło "
        "(input:, step:, field:, data:, tool:, tpl:, const:). Wartości z formularzy i JSON mają swój typ, z const:, step: "
        "i tpl: są tekstem. Zwrócony słownik to dane kroku (data:<id>.<pole>), jego klucz text to wynik dla człowieka. "
        "Są: round(x, miejsca), json.decode, json.encode, % i .format(). Nie ma f-stringów, try ani wyrażeń "
        "regularnych. Kod sprawdź i wypróbuj narzędziem builder_check_script przed zapisem. Używaj zamiast kroku agenta, gdy wynik da się policzyć z danych. Przykład: "
        '{"id": "vat", "pool": "system", "kind": "script", "title": "Policz VAT", "script_inputs": {"netto": '
        '"input:netto"}, "script": "def main(data):\\n    vat = round(float(data[\'netto\']) * 0.23, 2)\\n    '
        "return {'vat': vat, 'text': 'VAT: ' + str(vat)}\"}",
        "wywolanie_uslugi": "Krok service_call (pool systemowy) wywołuje operację usługi zewnętrznej bez agenta i idzie dalej: "
        "service_id, service_operation (nazwa operacji z builder_get_service) i call_params {argument: źródło}. Opcjonalne service_environment wybiera środowisko usługi: const:test, const:integration, const:preproduction, const:production albo źródło (np. input:srodowisko), którego wartość to nazwa środowiska. Pominięte to domyślne. Argumentem jest "
        "nazwa parametru operacji (ścieżka, zapytanie, nagłówek), body (całe ciało, źródło zwraca obiekt) albo body.pole.podpole "
        "(jedno pole ciała). Źródło jak w object_save (input:, step:, field:, data:, tool:, tpl:, const:), wartość dostaje typ ze "
        "schematu argumentu. Każdy wymagany argument musi mieć źródło, inaczej uwaga service_params_missing. Odpowiedź czytają "
        "dalsze kroki jak odpowiedź narzędzia agenta: tool:<krok>.<operacja>.<ścieżka> (@status) albo data:<krok>.<ścieżka>. "
        "Status poza 2xx i błąd połączenia kończą krok błędem, więc ścieżka błędu (przejście error) go obsłuży. "
        "Operacja z hold_minutes czeka w poczekalni i proces czeka razem z nią. Człowiek może ją zatrzymać, co kończy krok "
        "błędem. skip_hold: true na kroku service_call albo na kroku agenta (task) pomija poczekalnię: wywołania z tego kroku "
        "wychodzą od razu. Włącza go tylko człowiek w edytorze, zapis z nowym skip_hold: true zostanie odrzucony. "
        'Przykład: {"id": "kredyt", "pool": "system", "kind": "service_call", "title": "Sprawdź limit", "service_id": '
        '"<id usługi>", "service_operation": "credit", "call_params": {"city": "input:miasto", "body.Amount": "field:dane.kwota"}}.',
        "petla": "Pętla to para kroków w poolu systemowym: loop (początek) i loop_end (koniec, loop_of = id początku). "
        "Kroki między nimi (dowolne poole) powtarzają się. loop: loop_mode list (loop_items = źródło listy, np. "
        "data:<krok odczytu>.rekordy, field:<krok>.<pole tabeli>, step:<krok z tabelą>, input:<parametr>) albo count "
        "(loop_count albo loop_count_from = źródło liczby), loop_max (najwyżej przejść, ≤1000). Krok object_read daje "
        "data:<krok>.rekordy (lista wierszy z id) i data:<krok>.liczba, a record_order=random losuje rekordy. "
        "W środku pętli: data:<pętla>.element (bieżący element, np. data:petla.element.angielski), numer, liczba. "
        "Dane pętli udostępniają bieżący element, numer, indeks i liczbę przejść. "
        "Przejścia: loop next do pierwszego kroku w pętli, ostatni krok w pętli next do loop_end, "
        "loop_end next za pętlę. Bez przejść powrotnych, krok end nie może stać w pętli. "
        "Zadanie manualne w pętli ma w tytule numer przejścia, np. „Przetłumacz (2/5)”. Rule.value_from działa też w bramce.",
        "rozgalezienie_rownolegle": "Gałęzie pracujące jednocześnie to para kroków w poolu systemowym: fork (bramka wszystkie drogi naraz) "
        "i join (Połącz). Z fork wychodzi od 2 do 10 przejść next, każde to gałąź, i wszystkie muszą dojść do tego samego "
        "join (bez przejść między gałęziami, wyjścia poza parę i kroku end w gałęzi). Pary można zagnieżdżać. fork: "
        "branch_names (nazwy w kolejności przejść), transaction (true: zapisane rekordy są blokowane do join, błąd albo "
        "anulowanie cofa zapisy, wywołań usług i publikacji nie da się cofnąć), lock_timeout_seconds (domyślnie 300). "
        "Gałąź może mieć warunek, osobno dla każdego przejścia next z fork: when (z danych, bez AI, jak w bramce), "
        "condition (słowny, oceniany przez AI) albo nic (rusza zawsze). Gałąź z niespełnionym warunkiem nie rusza, a gdy "
        "nie rusza żadna, proces idzie od razu za join. Warunek słowny wymaga, żeby fork stał w torze agenta. "
        "join: join_mode all (czekaj na wszystkie, błąd dowolnej kończy krok błędem) albo first (idź dalej po pierwszej "
        "udanej, reszta jest anulowana). Dalsze kroki czytają wyniki gałęzi jak wyniki zwykłych kroków.",
        "zakres_narzedzi": "Krok task może zawęzić narzędzia agenta: scope {tools: [{service_id, operation}], "
        "servers: [{server_id, tools: [nazwy] albo null = cały serwer}]}. Zakres tylko odejmuje z narzędzi skilli agenta "
        "(MCP i usługi). scope_fallback (domyślnie true): gdy agent zgłosi brak narzędzia, krok idzie dalej z pełnym "
        "zakresem. O co chodzi w zadaniu i na czym się skupić wpisz w instructions.",
        "wskazane_elementy": "Krok task może wskazać elementy XBPM: refs [{kind: object|page|form|process, id, name}], "
        "najwyżej 10. Agent dostaje je w poleceniu i czyta narzędziem element_read (rekordy obiektu, definicja strony, "
        "formularza albo procesu), z prawami osoby uruchamiającej proces. W instructions napisz, co z nimi zrobić, np. "
        "„zrób taką samą stronę ze zmienionymi nagłówkami”. Wskazanie nie daje prawa zapisu: do tworzenia stron agent "
        "potrzebuje skilla z zakresem pages.",
        "bramka": "Krok gate ma co najmniej 2 przejścia next. Warunki jednej bramki są jednego rodzaju. Z danych (bez AI, "
        "zawsze ten sam wynik): przejście ma when {source, op: eq|ne|gt|gte|lt|lte|contains, value}, np. "
        '{"source": "data:aml.decyzja", "op": "eq", "value": "odmowa"}. Słowny (drogę wybiera AI): przejście ma condition, '
        "a krok instructions z pytaniem. Jedno przejście bez when i condition to droga w pozostałych przypadkach. "
        "Gdy o drodze decyduje wartość, którą agent albo usługa już zwraca, użyj when i poproś agenta o nią w bloku abpm-data.",
        "publikacja_wyniku": "Krok publish (pool systemowy) zostawia w Wynikach zadań formularz tylko do odczytu i idzie dalej "
        "bez czekania na człowieka: form (pola z source step|input|const|system). Domyślnie każde wejście w krok tworzy "
        "nowy wynik (result_update=false). result_update=true aktualizuje ostatni wynik tego kroku powiązany z tym samym "
        "rekordem: object_id, record_key (pole unikalne obiektu) i result_subject (źródło wartości klucza), a "
        "result_missing (create|error) mówi, co gdy wyniku nie ma. Podaj result_update jawnie: stary zapis z "
        "result_subject bez result_update wczytuje się jako aktualizacja. Status wyniku (filtr w Wynikach) to pierwsze pole "
        "formularza typu status, result_status zostaw puste. result_search (do 6 źródeł, w UI „Wartości do wyszukiwania wyniku”: po nich użytkownik znajduje wynik w wyszukiwarce Wyników, "
        "np. numer zamówienia albo NIP klienta). "
        "Agent kończy odpowiedź blokiem ```abpm-data z obiektem JSON (np. request_status, credit_request_no), a silnik zapisuje też "
        "surowe odpowiedzi jego narzędzi z oznaczeniem mock. Pole formularza czyta je przez source=step part=data path=a.b.0 "
        "albo part=tool_response operation=<operacja> path=a.b.0 (path @status, @mock to metadane), a dane ze zdarzenia przez "
        "source=input path=customer.company.companyName. W krokach obiektowych te same źródła to data:<krok>.<ścieżka> i "
        "tool:<krok>.<operacja>.<ścieżka>. Typy pól wyniku: status (options z key, label i tone success|danger|warning|info), "
        "amount (unit = waluta), data (obiekt jako pary), json. Tabela z listy obiektów: type table, columns z kluczami pól.",
        "przyklad_zapisu": {
            "id": "zapis",
            "pool": "system",
            "kind": "object_save",
            "title": "Zapisz klienta",
            "object_id": "<id obiektu>",
            "record_mode": "upsert",
            "record_key": "nazwa_firmy",
            "record_map": {"nazwa_firmy": "field:dane.firma", "obrot": "field:dane.obrot"},
        },
        "zaawansowane_odszukanie": "object_save z record_mode=upsert może zamiast record_key/record_keys mieć "
        "record_match: do 8 reguł sprawdzanych po kolei. Reguła: filters (drzewo filtra jak record_filters, pola unikalne "
        "albo filtrowalne, wartości to źródła z kroków przed zapisem), on_one (update|skip|fail, gdy znaleziono jeden "
        "rekord), on_many (update_first|fail|next, gdy kilka). Brak trafień albo pusta wartość warunku przechodzi do "
        "następnej reguły, a po ostatniej działa record_match_fallback (create|skip|fail). Wynik kroku i audyt "
        "(object_record.match) mówią, która reguła trafiła.",
        "przyklad_odszukania": {
            "record_mode": "upsert",
            "record_match": [
                {
                    "filters": {
                        "op": "and",
                        "items": [{"field": "nip", "op": "eq", "value": "data:weryfikacja.nip"}],
                    }
                },
                {
                    "filters": {
                        "op": "and",
                        "items": [
                            {"field": "e_mail", "op": "eq", "value": "input:email"},
                            {"field": "nazwisko", "op": "eq", "value": "input:nazwisko"},
                        ],
                    },
                    "on_many": "fail",
                },
            ],
            "record_match_fallback": "create",
        },
        "obsluga_bledow": "error_handling: default (proces z Ustawień, domyślnie), process (wtedy error_process_id: id "
        "innego, opublikowanego procesu) albo none (po błędzie nic się nie uruchamia). Proces obsługi dostaje parametry "
        "error_message, process_name, step_title, run_id, run_link, started_at, source, jeśli ma takie pola w inputs.",
        "punkty_kontrolne": "checkpoints: punkty kontrolne, czyli linie poziome na procesie, w których agent sprawdza "
        "dotychczasowe przejście (liczby, dane, wybraną drogę). Element: {id, title, after, instructions, agent_id, "
        "model, assignees, notify}. after to id kroków tuż nad linią: linia przecina każde przejście next wychodzące "
        "z tych kroków i ich poprzedników na kroki pod nią, więc także pozostałe gałęzie na tej wysokości. Przy "
        "gałęziach równoległych punkt czeka na wszystkie, które ruszyły. W pętli sprawdza każde przejście. Linie nie "
        "mogą się krzyżować ani leżeć w tym samym miejscu, a after nie może obejmować tylko końca procesu. "
        "instructions: co sprawdzić, konkretnie. agent_id pusty = agent pierwszego toru, model: inny, np. "
        "mocniejszy. Agent ma tylko narzędzia odczytu. Gdy ma uwagi albo poprawki, człowiek (assignees jak w "
        "zadaniu manualnym) przyjmuje wszystkie albo wybrane, idzie dalej bez zmian albo odrzuca cały proces. "
        "Gdy wszystko się zgadza, proces idzie dalej sam. Dodanie i zmiana: builder_edit_process "
        "(checkpoints, remove_checkpoints). Przykład: "
        '{"id": "sumy", "title": "Sprawdź sumy", "after": ["policz"], "instructions": "Czy brutto to netto plus VAT."}',
        "kanaly_aplikacji": "channels (Dostępny w): lista aplikacji zewnętrznych, z których osoba uruchomi proces, "
        "każdy rodzaj najwyżej raz. kind: desktop (maskotka na pulpicie, tekst zaznaczony w dowolnej aplikacji), "
        "mail (Outlook, Gmail, otwarta wiadomość), salesforce (rekord Salesforce), mobile (aplikacja na telefon: "
        "tekst wpisany albo udostępniony z innej aplikacji). input_key: klucz parametru z inputs, "
        "do którego trafia tekst (pusty = dane wejściowe przebiegu). mail (tylko kind mail): {subject, body, sender, "
        "attachments} z kluczami parametrów, część bez klucza trafia do danych wejściowych. show_result: true = wynik "
        "wraca od razu do aplikacji. Aplikacja widzi proces tylko wtedy, gdy osoba widzi go w XBPM, jest opublikowany, a "
        "globalny przełącznik integracji kanału (Ustawienia, Integracje) jest włączony. "
        "Zmiana samych kanałów: builder_set_process_channels.",
        "harmonogram": "Start procesu to trigger.kind manual, form, event, object albo process. Harmonogram to zwykłe "
        "zdarzenie: utwórz usługę builder_create_trigger z kind schedule (event_name i config {cron}), a w procesie "
        "ustaw trigger.kind = event i trigger.event = event_name tej usługi. Stałe wartości parametrów leżą w "
        "trigger.params.",
        "start_z_formularza": "Proces uruchamiany usługą wyzwalającą kind form dostaje trigger {kind: form}. Sam "
        "formularz i wskazanie procesu (config.process_id) leżą w usłudze. Formularz może być rozmową "
        "(config.conversation {enabled, max_turns, followup_field, history_param, manual_message}): po odpowiedzi "
        "osoba zadaje kolejne pytania, każde uruchamia ten sam proces z całą dotychczasową rozmową. "
        "Bezpieczny wzorzec odpowiedzi na dane klienta: najpierw krok object_read z filtrami z pól formularza "
        "(np. e-mail i numer zamówienia), bramka gate z warunkiem na krawędzi (when: source data:<id kroku odczytu>.liczba, value 1), dopiero "
        "potem agent odpowiada tylko na podstawie tego rekordu, a przy braku zgodności krok manual (kontakt ręczny). Gdy ocenę zgodności robi agent, niech zwróci dane z "
        "polem pewnosc (0 do 100), a bramka z warunkiem gte 90 na data:<id kroku>.pewnosc puszcza do odpowiedzi, "
        "krawędź domyślna prowadzi do kroku manual (nic nie wychodzi na zewnątrz poniżej progu).",
        "start_z_obiektu": "Proces dla rekordu obiektu: trigger {kind: object, object_id}. Parametr z rekordem (inputs, "
        "type record) dodaje się sam. Przy starcie i w kroku subprocess parametr record przyjmuje id rekordu albo "
        "pola nowego rekordu (obiekt {klucz_pola: wartość}, co najmniej wymagane), wtedy rekord powstaje przy starcie. "
        "W param_map pola podaje się osobno: {klucz_parametru.klucz_pola: źródło}.",
        "podprocesy": "Proces pomocniczy ma trigger.kind = process (nie startuje ręcznie ani z czatu, tylko z kroku "
        "subprocess innego procesu). Jego parametry to inputs, a pole help każdego parametru mówi AI, co ma tam trafić. "
        "Krok subprocess przekazuje wartości na dwa sposoby: param_prompt (tryb prosty, AI buduje wszystkie brakujące "
        "parametry według schematu inputs i opisów) albo param_map {klucz_parametru: źródło} (źródła jak w record_map: "
        "input:, step:, field:, data:, const:, a ask:<opis> oddaje ten parametr AI). Wymagane parametry muszą mieć "
        "źródło albo musi być param_prompt.",
        "plik_na_wejsciu": "Osoba uruchamiająca dołącza plik: w inputs pole {label, type: file, required}. "
        "Plik trafia do katalogu attachments/ agentów, więc agent potrzebuje skilla z grupą „Odczyt plików” albo z "
        "serwerem MCP, którego narzędzia przyjmują ścieżkę pliku (patrz praca_na_plikach).",
        "praca_na_plikach": "PDF, Word i Excel obsługują dodatki X-Reader i X-Office (serwery MCP o tych nazwach, "
        "builder_list_mcp_servers, gdy ich nie ma, instaluje je administrator w Ustawieniach, zakładka Dodatki). Wzór: "
        "parametr startu typu file, krok agenta ze skillem z tym serwerem, w instructions konkretne zmiany (np. obróć o "
        "90 stopni, dopisz ZATWIERDZONE u góry pierwszej strony). Narzędzia zmieniające zapisują nowy plik i oddają "
        "{file, download}. Dalsze kroki i formularze biorą go jako tool:<krok>.<narzędzie>.file (np. "
        "tool:krok.stamp.file, tool:krok.arrange.file, tool:krok.edit.file), a kolejny agent dostaje to samo źródło "
        "w swoim wejściu i podaje narzędziu jako file. Wynik do pobrania: pole typu file z tym źródłem.",
        "grafiki": "Ikony 3D, grafiki i jednostronicowe dokumenty z ikonami (PNG, JPG, PDF) robi dodatek X-Render "
        "(serwer MCP o tej nazwie: find_icons, render_icons, render_scene, render_document). Zdjęcia z opisu robi "
        "generate_image, gdy w ustawieniach dodatku jest serwer obrazów (instalator w repozytorium x-render, "
        "katalog image-server). Narzędzia oddają "
        "files z polem show, które agent wstawia do odpowiedzi, żeby pokazać obraz w czacie. W procesie plik to "
        "tool:<krok>.render_document.files.0.file.",
        "stale_dane_startu": "Stałe wartości z trigger.params są wartościami domyślnymi przy starcie manual, form i object (przy event "
        "dokłada je samo zdarzenie): "
        "formularz startu pokazuje je wypełnione, a start bez podanej wartości bierze stałą. Parametr może więc "
        "zostać wymagany, nawet gdy wpisuje go tylko proces.",
        "rekord_na_wejsciu": "Proces uruchamiany dla rekordu: w inputs pole {label, type: record, object_id}. "
        "Wartość przy starcie to id rekordu, agenci dostają jego treść (poufne jako [POUFNE]), a przy rekordzie "
        "obiektu pojawia się wtedy ten proces pod przyciskiem „Uruchom proces”.",
        "asystent_zadania": "Przy zadaniu (manual, review, zapoznanie) człowiek sam wybiera w czacie agenta do pomocy, w kroku nic się "
        "nie ustawia. Krok manual w torze agenta (pool: id toru z agent_id) wykonuje nadal człowiek, a ten agent jest "
        "domyślnie wybrany w czacie. Przy manual agent czyta formularz i proponuje wartości, które człowiek przyjmuje "
        "albo odrzuca. Przy review i zapoznaniu tylko wyjaśnia. Nie trzeba do tego dodawać agentowi narzędzi.",
        "przydzial_zadania": "Zadanie z kroku manual albo review widzą osoby z dostępem do procesu. Krok może mieć "
        "assignees {user_ids, group_ids, only, sources, split}: wskazane osoby i grupy użytkowników widzą zadanie dodatkowo, a przy "
        "only=true tylko one (i administrator). Grupy i ich członków zakłada administrator w Konfiguracji (Grupy), "
        'ich id zwraca builder_list_groups. sources: osoby i grupy z danych przebiegu, np. ["input:odbiorcy"] '
        "(parametr inputs typu user albo group, wartość to id osoby albo grupy), także field:<krok>.<pole> i "
        "data:<krok>.<ścieżka>. split=true (tylko manual): każda osoba, także każdy członek grupy, dostaje własne "
        "zadanie, a krok idzie dalej, gdy wszyscy odpowiedzą. split=false: jedno wspólne zadanie.",
        "powiadomienie_dla_grupy": "Zadanie do odhaczenia: krok manual z ack=true (bez formularza), title i "
        'instructions to tytuł i treść, które mogą zawierać wstawki {input:<parametr>}, np. title "{input:tytul}". '
        "Człowiek widzi treść i przycisk „Zrobione”. notify=true (manual i review): maskotka na pulpicie pokazuje "
        "nowe zadanie jako powiadomienie systemowe. Gotowy wzorzec: inputs [{label: Odbiorcy, key: odbiorcy, type: "
        "group}, {label: Tytuł, key: tytul, type: text}, {label: Treść, key: tresc, type: textarea}], pool systemowy, "
        'krok manual {ack: true, notify: true, title: "{input:tytul}", instructions: "{input:tresc}", assignees: '
        '{sources: ["input:odbiorcy"], split: true}} i krok end. Parametr type user to jedna osoba.',
        "element_obiekt": "Formularz kroku manual może zawierać pole typu object {label, type: object, object_id, "
        "filters: drzewo filtra jak record_filters (wartości to źródła input:, step:, field:, const:) albo "
        "records_from: id kroku object_read tego obiektu, save: true, editable: true}. Człowiek widzi rekordy obiektu "
        "w układzie obiektu i poprawia je, poprawki zapisują się w rekordach (gdy save) z audytem "
        "object_record.correct i idą dalej w przebiegu jako tabela. editable: false = tylko podgląd.",
    },
    "service_operation": {
        "name": "get_rates",
        "method": "GET",
        "path": "/rates/{table}",
        "zapytanie": 'W usłudze systemu z dodatku (np. bazy danych) operacja to zapytanie: {protocol: "query", title, read_only: true, '
        'query: {mode: "saved", text: "SELECT miasto, suma FROM zamowienia WHERE rok = :rok", max_rows: 200}}. Parametr w SQL to :nazwa, a w '
        "JSON i poleceniach {{nazwa}}, XBPM przekazuje wartość osobno. Zapytanie, z którego skorzystasz ponownie, zapisz jako operację: "
        "wtedy wywoła je agent (narzędzie) i krok service_call. Zawsze najpierw builder_check_query.",
        "uwaga": "effect_class mówi, czy skutek operacji zapisu da się cofnąć: reversible (jest operacja odwrotna, np. "
        "DELETE po utworzeniu), restorable (da się przywrócić poprzednią wartość), compensable (np. wysłany mail albo "
        "faktura, zostaje korekta), irreversible (np. przelew, usunięcie bez kosza), unknown (nie wiadomo, domyślnie). "
        "Trafia do dziennika skutków przebiegu. Nie zgaduj: bez pewności zostaw unknown. "
        "hold_minutes (0 do 1440, tylko effect_class irreversible, domyślnie 0 = wyłączona) to poczekalnia: wywołanie z "
        "przebiegu czeka tyle minut i człowiek może je zatrzymać, zanim wyjdzie. Krok service_call czeka na wynik, a agent "
        "dostaje od razu numer zamiast wyniku. Wyjątek na kroku procesu to skip_hold. Możesz poczekalnię włączyć "
        "i wydłużyć. Skraca ją, wyłącza i omija tylko człowiek w UI. "
        "fresh_seconds (0 do 3600, tylko read_only, domyślnie 0 = wyłączone) to ważność odczytu: to samo pytanie agentów "
        "jednego właściciela dostaje w tym czasie wcześniejszy wynik ze znacznikiem czasu, a zapis w usłudze go kasuje. "
        "Ustawiaj tylko na życzenie człowieka i nie dla kwot, stanów ani uprawnień. "
        "Pochodzenie danych: XBPM oznacza wartości jako zaufane (definicja procesu, człowiek z firmy), wewnętrzne (własne "
        "obiekty i usługi) albo obce (poczta, formularz publiczny, WWW, zdarzenia, pliki, zewnętrzne MCP). Wartość złożona "
        "dostaje najgorszą etykietę, a agent po przeczytaniu obcej treści daje obcy wynik. Usługa, która zwraca treść spoza "
        "firmy, ma settings.external_data=true (przy tworzeniu argument external_data w builder_create_service). Argument "
        "sterujący (adresat, numer konta, adres URL, polecenie, identyfikator do zmiany albo usunięcia) bierz ze stałej, "
        "z własnego obiektu albo z formularza człowieka, a obcą treść przekazuj tylko jako treść. Raport obcych wartości "
        "widać w Przebiegach. Etykiety niczego nie blokują i żadne narzędzie ich nie zdejmuje. "
        "Tryb MOCK usługi zwraca response_example albo nazwane przykłady mock_examples "
        "[{name, status, body, when_field, when_equals}]. Przykład z regułą (pole żądania, np. body.CaseType, równe wartości) "
        "wygrywa, bez reguły działa pierwszy. Człowiek wybiera aktywny przykład na widoku operacji, a zapis trafia do ustawień "
        "usługi (settings.mock_active {operacja: nazwa}, brak wpisu = wg reguły). Import swaggera sam buduje przykłady odpowiedzi ze schematu.",
    },
}


#: plik ``mcpServers`` (standard de facto Claude Desktop, Claude Code, Cursor, VS Code)
MCP_FILE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "mcpServers": {
            "type": "object",
            "description": "nazwa serwera → serwer (VS Code: klucz servers)",
            "additionalProperties": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["stdio", "http", "sse"]},
                    "command": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "env": {"type": "object", "additionalProperties": {"type": "string"}},
                    "url": {"type": "string"},
                    "headers": {"type": "object", "additionalProperties": {"type": "string"}},
                },
            },
        }
    },
}


def schema_for(kind: str) -> dict[str, Any]:
    if kind == "mcp":
        return {
            "kind": kind,
            "schema": MCP_FILE_SCHEMA,
            "example": {
                "mcpServers": {
                    "wiki": {
                        "type": "http",
                        "url": "https://mcp.example.com/mcp",
                        "headers": {"Authorization": "Bearer ${TOKEN_WIKI}"},
                    },
                    "fs": {
                        "command": "npx",
                        "args": ["-y", "@modelcontextprotocol/server-filesystem"],
                    },
                }
            },
            "uwaga": "Wartość ${NAZWA} to placeholder: w env zostaje do uzupełnienia, w nagłówku Bearer wskazuje "
            "poświadczenie o nazwie zapisanej wielkimi literami z podkreśleniami (Token wiki → TOKEN_WIKI). "
            "Typ sse jest dodawany jako http. Pola inputs, disabled, timeout są pomijane. "
            "Gotowe pakiety: builder_list_mcp_packages, builder_get_mcp_package i builder_install_mcp_package "
            "(tylko HTTP bez zmiennych środowiskowych, reszta po stronie człowieka).",
        }
    if kind == "repair":
        return {
            "kind": kind,
            "schema": {
                "type": "object",
                "properties": {
                    "case": "sprawa naprawy: kind start (zdarzenie nie uruchomiło procesu) albo step (przebieg stanął na kroku)",
                    "status": "analysing, awaiting (czeka na człowieka), resolved, discarded",
                    "proposal": "ai, confidence 0 do 100, fields (parametr → path, value, confidence, reason), fixes i needs (krok), ops (zmiany procesu), warnings",
                    "tasks": "resume_task_id (wznów proces z danymi, uprawnienie do uruchamiania) i process_task_id (zmiana procesu, uprawnienie do edycji i publikacji)",
                },
            },
            "example": {
                "list": "builder_list_repair_cases",
                "approve_data": {
                    "case_id": "<id>",
                    "task": "resume",
                    "decision": "approve",
                    "values": {"orderid": "1"},
                },
                "approve_process": {
                    "case_id": "<id>",
                    "task": "process",
                    "decision": "approve",
                    "mode": "continue",
                },
            },
            "uwaga": "AI nigdy nie wznawia procesu sama. Decyzję podejmuje człowiek, więc najpierw pokaż propozycję "
            "z pewnością i ostrzeżeniami, a dopiero na jego polecenie użyj builder_resolve_repair_case.",
        }
    if kind == "agent":
        model: Any = agents.AgentSpec
    elif kind == "process":
        model = processes.ProcessSpec
    elif kind == "form":
        model = forms.Form
    elif kind == "object":
        model = objects.ObjectSpec
    elif kind == "form_template":
        model = form_library.TemplateSpec
    elif kind == "guide":
        model = guides.GuideSpec
    elif kind == "page":
        model = pages.PageSpec
    elif kind == "service_operation":
        model = services.OperationDef
    else:
        raise DomainError(
            "builder.unknown_kind",
            f"Nieznany rodzaj „{kind}”. Dostępne: {', '.join(SCHEMA_KINDS)}.",
        )
    out: dict[str, Any] = {"kind": kind, "schema": model.model_json_schema()}
    if kind in _EXAMPLES:
        out["example"] = _EXAMPLES[kind]
    return out

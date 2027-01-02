# CHANGELOG — A21 builder

## 0.100.0 (2027-01-02)
- Przewodnik stylu stron opisuje zdjęcie z trybu fotorealistycznego (`ui.page_photo`).

## 0.99.0 (2027-01-02)
- Schemat procesu opisuje `refs` kroku task.

## 0.98.0 (2027-01-02)
- Przewodnik opisuje `generate_image` dodatku X-Render (zdjęcia z opisu).

## 0.97.0 (2027-01-02)
- Przewodnik opisuje dodatek X-Render (ikony 3D, grafiki i dokumenty).

## 0.96.0 (2027-01-01)
- `builder_set_record_interval`: odstęp odpytywania usługi „Rekord zewnętrzny”. `builder_set_object_source` opisuje `changed_field`.

## 0.95.0 (2027-01-01)
- `builder_set_catalog_command`: zmiana polecenia listy tabel i kolumn systemu (prawo do ustawień), `builder_list_connectors` pokazuje `catalog`.

## 0.94.0 (2027-01-01)
- `builder_list_object_interfaces`, `builder_save_object_interface`: zwykła usługa jako źródło obiektów zewnętrznych.

## 0.93.0 (2027-01-01)
- `builder_set_page_style` przyjmuje `system_off` i `look`, pominięty `css` zostaje bez zmian.

## 0.92.0 (2027-01-01)
- Systemy z dodatków (np. bazy danych): `builder_list_connectors`, `builder_list_tables`, `builder_check_query`, pole `connector` w `builder_create_service` i operacje `protocol: query`.
- Obiekty zewnętrzne: `builder_preview_external`, `builder_set_object_source` i `external` w `builder_create_object`.

## 0.91.0 (2027-01-01)
- Obiekty: schemat opisuje przejścia wartości, listy zależne, typy obiektu i reguły walidacji.

## 0.90.0 (2026-12-31)
- `builder_check_script`: sprawdzenie i próbne uruchomienie kodu kroku „Skrypt”.

## 0.89.0 (2026-12-31)
- Narzędzia stron bez `parent_id`, `in_menu` i `inherit`. Pomocnik w edytorze tworzy zwykłe strony i łączy je przyciskami albo menu `navbar`.

## 0.88.0 (2026-12-31)
- `builder_set_guest_source` ustawia tylko grupy gości i pola formularza z danych gościa.

## 0.87.1 (2026-12-31)
- Opis strony dla agentów: komponent `addon` (klocek dodatku, np. rozmowa z Talkera).

## 0.87.0 (2026-12-31)
- Narzędzia usług: nagłówki usługi i operacji, metody HEAD i OPTIONS.

## 0.86.2 (2026-12-31)
- `users_of` w publicznym API modułu (czat na ekranie nie usuwa elementu w użyciu).

## 0.86.1 (2026-12-30)
- `process_schema`: opis asystenta zadania zgodny z wyborem agenta w czacie.

## 0.86.0 (2026-12-30)
- Narzędzia usuwające (`builder_delete_*`, `builder_uninstall_mcp_package`, narzędzia dodatków z `effect=delete`) są oznaczone `destructive`: w rozmowie z obcą treścią zapisują prośbę do decyzji człowieka.
- Budowniczy nie włącza `foreign_shell` procesu, a zapis całej definicji bez tego pola go nie wyłącza.

## 0.85.0 (2026-12-30)
- `builder_list_guest_groups`, `builder_set_guest_source` przyjmuje `group_ids` i zakłada grupę z rekordów usługi.

## 0.84.0 (2026-12-30)
- `process_schema` opisuje pracę na plikach: X-Reader i X-Office w kroku agenta i nowy plik w dalszych krokach.

## 0.83.0 (2026-12-29)
- `builder_set_guest_source`: goście usługi z rekordów obiektu. Agent nie widzi gości ani kodów i nie wysyła zaproszeń.

## 0.82.0 (2026-12-29)
- Skill z grupą `view` („Obsługa ekranu”, czat na ekranie): opis narzędzi skilla ją wymienia, `builder_create_skill` i `builder_update_skill` ją przyjmują.

## 0.81.0 (2026-12-29)

- Opisy narzędzi: link publiczny strony to usługa „Strona”, ustawia ją tylko człowiek.

## 0.80.0 (2026-12-29)

- Narzędzia stron i pomocnik strony składają klocki strony WWW (menu, baner, kafle, pytania, stopka, tła i kotwice sekcji).

## 0.79.0 (2026-12-29)

- Opis stron mówi o paczce na własny serwer (pobiera ją człowiek na ekranie linku publicznego).

## 0.78.0 (2026-12-29)

- `builder_get_page` podaje tablety pokazujące stronę (nazwa, czy połączony). Opis stron wyjaśnia kiosk i urządzenia. Strona z tabletami jest chroniona jak ta z linkiem publicznym: wersję i nazwę zmienia człowiek.

## 0.77.1 (2026-12-29)
- Strony z linkiem publicznym (i ich strony nadrzędne): `builder_publish_page` i zmiana nazwy albo strony nadrzędnej są odmawiane, robi to człowiek.

## 0.77.0 (2026-12-29)
- Strony publiczne: `builder_get_page` mówi, czy link publiczny jest włączony (`public_link`), schemat strony opisuje zasady dla gości. Włączenia linku żadne narzędzie nie ma.

## 0.76.0 (2026-12-29)
- Pomocnik w edytorze strony (`page_helper.py`): agent systemowy, narzędzia tylko w jego rozmowie, zmiany wyłącznie otwartej strony, nowych podstron i tego, co sam utworzył. API `GET /page-helper`, `POST /page-helper/{id}`.
- Narzędzie `builder_edit_page` (części szkicu strony), wynik zapisu strony ma też `layout`. Schemat strony opisuje sekcje i przyciski.

## 0.75.0 (2026-12-29)
- `builder_set_page_style`: wygląd strony (element `style`, dziedziczenie po stronie nadrzędnej), w odpowiedzi liczba usuniętych fragmentów.

## 0.74.0 (2026-12-29)
- Schemat i opisy stron: galeria (`gallery`), kalendarz (`calendar`), kanban (`kanban`), przekazywanie wartości do formularza (`prefill`). Obiekty: `date_format` pól daty i rezerwacje bez nakładania (`booking`).

## 0.73.0 (2026-12-29)
- Schemat i opisy stron: przycisk, `open_page_id`, podstrony (`parent_id`, `in_menu`). Usuwanie strony i procesu sprawdza, czy strony z nich korzystają.

## 0.72.0 (2026-12-29)
- Schemat strony: komponent `form` przyjmuje `sections` (własny układ pól z etykietami i podpowiedziami).

## 0.71.3 (2026-12-28)
- `builder_create_trigger` opisuje kontrakt odbiornika SOAP (`config.contract`: operacje albo WSDL z plikami XSD).

## 0.71.2 (2026-12-28)
- `builder_save_knowledge_relation` przypina też elementy XBPM (przebieg, rozmowa, plik z Biblioteki, rekord), tylko dostępne dla osoby.

## 0.71.1 (2026-12-28)
- Opis `builder_list_knowledge_relations` mówi o wpisach agenta w tle. Cudzych prywatnych wpisów Budowniczy nie dostaje.

## 0.71.0 — 2026-12-28
- Powiązania wiedzy: `builder_list_knowledge_relations`, `builder_save_knowledge_relation`, `builder_delete_knowledge_relation` (tylko ze źródła utworzonego w rozmowie). Odbiorcy treści obowiązują jak w UI.

## 0.70.0 — 2026-12-28
- Nowe narzędzie `builder_get_step_programs`: programy kompilatora i wyniki próby w cieniu (tylko odczyt).

## 0.69.0 — 2026-12-28
- Nowe narzędzie `builder_set_object_api`: włącza albo wyłącza pobieranie rekordów obiektu przez API zewnętrzne. Klientów API i ich sekretów narzędzia nie tworzą.

## 0.68.1
- Serwer MCP obsługiwany przez dodatek widać na liście i da się go dodać do skilla, ale nie zmienia go Budowniczy (odsyła do dodatku). Udostępnienie elementu dodatku agentom zostaje decyzją człowieka.

## 0.68.0 — 2026-12-27
- Narzędzia z dodatków (`router.agent_tools`) jako `builder_<dodatek>_<nazwa>` dla agentów z zakresem, który poda dodatek. Platforma daje użytkownika przebiegu, informację o obcych danych, strażnika rozmowy przewodnika, usuwanie tylko w tej rozmowie, limit zapisów i audyt.

## 0.67.0 — 2026-12-27
- Schemat operacji usługi opisuje `control`. Agent nie może rozbroić argumentów sterujących (nowa usługa i zmiana operacji), a zmiana przez Budowniczego zachowuje ustawienia człowieka.
- `builder_edit_process`: `checkpoints` i `remove_checkpoints`, usunięcie kroku przesuwa linię na poprzedników. Schemat procesu opisuje punkty kontrolne.

## 0.66.0 — 2026-12-27
- `builder_list_processes`: filtr `startable` (tylko te, które można teraz uruchomić ręcznie).

## 0.65.0 — 2026-12-27
- `builder_list_triggers`: szukanie `q` i strony (`limit`, `offset`, `total`), najwyżej 50 usług w odpowiedzi.

## 0.64.0 — 2026-12-26
- Schemat procesu opisuje warunki gałęzi bramki „wszystkimi naraz”.

## 0.64.1 — 2026-12-26
- `builder_list_repair_cases` i `builder_get_repair_case` pokazują tylko sprawy procesów, które widzi użytkownik (jak ekran napraw).

## 0.63.0 — 2026-12-26
- Schemat procesu bez usuniętego pola `proof`.

## 0.62.0 — 2026-12-26
- Narzędzie `builder_get_autonomy_report` (tylko odczyt raportu z modułu `autonomy`). Znacznika kroku obowiązkowego i przyszłych mandatów agent nie zmienia, to decyzja człowieka.
- `hold_minutes` operacji (pominięte zostaje bez zmian) i `skip_hold` kroku w narzędziach i schematach.
- Agent może poczekalnię włączyć i wydłużyć. Skrócenie, wyłączenie, zmiana klasy skutku, usunięcie operacji z poczekalnią i nowe `skip_hold` są odrzucane w kodzie (`hold_guard.py`).
- Schemat procesu opisuje pole kroku `proof` („Wynik z dowodem”).
- `builder_update_process` sprawdza wersję szkicu: `base` albo wersja widziana w tym przebiegu (`seen.py`). Nieaktualna: komunikat, żeby wczytać proces od nowa. `builder_get_process` i zapisy procesu zwracają `revision`.
- Bez nowych narzędzi dla przyjmowania zadań i obecności: to działania osoby przy ekranie, nie elementy do budowania.

## 0.61.0 — 2026-12-26
- `external_data` w `builder_create_service` i opis pochodzenia danych w schematach Budowniczego.
- `builder_list_agents` filtruje po `model`, `effort`, `skill_id`, `has_sub_agents`, a `builder_list_processes` po `trigger`, `human_tasks`, `published`, `agent_id` (zwraca też `trigger_kind` i `human_tasks`).

## 0.60.0 — 2026-12-25
- Czat w edytorze procesu (`process_chat.py`): `GET /api/processes/{id}/assistant`, `GET /api/processes/{id}/assistant/agents`, `POST /api/processes/{id}/assistant`. Wybór tylko z agentów z pełnym zakresem Budowniczego.
- W rozmowie przy procesie strażnik pozwala zmieniać szkic tego jednego procesu, mimo że nie powstał w rozmowie. Publikacja, usunięcie, folder i widoczność zostają człowiekowi. Osobny fragment promptu `PROCESS_PROMPT`.
- Narzędzie `builder_edit_process` (zakres `processes`): zmienia wybrane kroki, przejścia, agentów i pola szkicu bez przesyłania całej specyfikacji.
- `effect_class` operacji w `builder_add_operation`, `builder_update_operation` (pominięte zostaje bez zmian) i w schemacie `service_operation`.
- `fresh_seconds` operacji odczytu w tych samych narzędziach i schemacie, pominięte przy zmianie zostaje bez zmian.

## 0.59.0 — 2026-12-24
- Narzędzie `builder_get_process_doctor` (odczyt materiału i diagnozy Doktora).

## 0.58.0 — 2026-12-24
- Narzędzie `builder_organize_results` (lista, nazwa folderu procesu, przenoszenie wyniku).

## Niewydane
- Schemat procesu opisuje krok „Skrypt”.
- Foldery: parametr `folder` („A/B/C”, brakujące foldery powstają) w narzędziach tworzących agenta, proces, skill, wiedzę, usługę, obiekt, stronę, szablon formularza, przewodnik i wyzwalacz oraz nowe narzędzie `builder_move_to_folder` (także serwery MCP, pusty folder = katalog główny). Błąd folderu nie cofa utworzenia elementu (`folder_error` w wyniku).
- Narzędzia `builder_list_roles`, `builder_create_role`, `builder_update_role` (zakres `packages`, wymagają zarządzania użytkownikami). Uprawnień administracyjnych agent nie nadaje, ról nie usuwa.
- Bramka równoległa: `builder_get_schema(process)` opisuje kroki `fork` i `join`. Zakres `processes`: `builder_get_run` (stan przebiegu z gałęziami) i `builder_resume_run` (wznowienie od kroku `from_step`, zatrzymanie przed `stop_at`).
- Opis `credential_id` w narzędziach serwerów MCP mówi też o poświadczeniu `sigv4`.
- `builder_set_agent_desktop` przyjmuje też `mobile` („Dostępny w aplikacji mobilnej”), wymagane jest tylko `id` i co najmniej jeden przełącznik. Schemat procesu zna kanał `mobile`.
- Zakres `mcp`: `builder_install_agent_package` (skill i agent z paczki tematycznej, serwery MCP muszą być już zainstalowane).
- Zakres `mcp`: `builder_list_portal_packages` (podgląd katalogu paczek z portalu z bufora, tylko odczyt).
- Zakres `mcp`: narzędzia katalogu pakietów MCP `builder_list_mcp_packages`, `builder_get_mcp_package`, `builder_install_mcp_package` (tylko HTTP bez zmiennych środowiskowych, stdio i wartości zmiennych zostają człowiekowi), `builder_uninstall_mcp_package` (tylko w rozmowie przewodnika i tylko serwery z tej rozmowy), `builder_export_mcp_package` (plik w `file_text`), `builder_import_mcp_package` (domyślnie `dry_run`), `builder_list_agent_packages`, `builder_get_agent_package`. Klucze `credential*` w odpowiedziach są jako `auth*` (redakcja wyników maskuje poprzednie). Brak `builder_install_agent_package` do czasu instalacji paczek agentów (faza 6).
- Narzędzie `builder_set_agent_desktop` (zakres `agents`): włącza albo wyłącza „Dostępny w aplikacji desktop” agenta bez zmiany reszty konfiguracji. Schemat agenta opisuje pole `desktop`.
- Narzędzie `builder_list_groups` (zakres `processes`, odczyt): grupy użytkowników z id do `assignees`. Schemat procesu opisuje `assignees.sources` i `split`, krok manual `ack` i `notify`, parametry typu `user` i `group` oraz wzorzec „Powiadomienie dla grupy”.
- Narzędzie `builder_ai_usage` (zakres `processes`, tylko odczyt, tylko administrator): sumy wykorzystania AI za ostatnie dni (wywołania, tokeny, koszt z CLI, średni i najdłuższy czas, błędy) i grupy po procesie, agencie, użytkowniku, modelu albo źródle z sortowaniem i filtrami.
- Narzędzia `builder_list_record_triggers` i `builder_save_record_trigger` (zakres `objects`, moduł `quick_actions`): wyzwalacze rekordów (proces po utworzeniu albo zmianie rekordu), schemat `wyzwalacze_rekordow` w `builder_get_schema(object)`.
- Źródło wiedzy `kind: files` w `builder_create_knowledge` i `builder_update_knowledge` (bez `value`, ustawienia `max_file_mb` i `file_types`). Nowe narzędzie `builder_list_knowledge_files` (tylko odczyt): pliki źródła i jego limity.
- Schemat strony opisuje komponenty `chat` (Chat z agentem) i `form` (Formularz rekordu) oraz pole `layout`, schemat obiektu nazwane układy rekordu (`layouts`) z przykładami. Usunięcie agenta używanego przez czat strony zgłasza tę stronę.
- Schemat strony opisuje komponent `timeline` (oś czasu: pola początku i końca, kolor, zakres, kierunek, wskaźnik „teraz”, pola boxa i szczegółów) z przykładem.
- Schemat strony (`builder_get_schema(page)`) opisuje komponent `clock` i nowe opcje wykresów (serie, stos, top N, paleta, legenda, format liczb, linia celu) z przykładem.
- `builder_ui_languages` przyjmuje `field_ref` i zwraca wartości pola w innych językach (etap 8b).
- Narzędzie `builder_ui_languages` (zakres processes, tylko odczyt): języki interfejsu, dwa główne i liczba poprawionych tekstów.
- Narzędzie `builder_token_limits` (zakres processes, tylko odczyt): limity tokenów osoby ze zużyciem, wyłącznik, dla administratora także limity agentów systemowych.
- `builder_record_access` (historia dostępu do rekordu) oraz opis rozmowy w formularzu (`config.conversation`) i wzorca zabezpieczenia danych w `builder_create_trigger` i schemacie procesu.
- `builder_create|update_knowledge` nie ustawia `config.writable` (zmiany plików w katalogu włącza człowiek w UI), komunikat eskalacji o tym mówi.
- Narzędzie `builder_set_process_channels` (zakres procesów, strażnik jak zmiana procesu): kanały aplikacji zewnętrznych w szkicu, schemat `kanaly_aplikacji` w `builder_get_schema(process)`.
- Budowniczy nigdy nie nadaje powłoki ani komend lokalnych (audyt bezpieczeństwa pkt 11): `builder_create_skill` odrzuca `shell` i `cmd:<id>`, `builder_update_skill` nie zmienia tych wpisów, `builder_create|update_agent` nie dodaje skilla z nimi (zabrać wolno). Dotyczy także przepustki administratora.
- Narzędzia `builder_list_quick_actions` i `builder_save_quick_action` (zakres `objects`, moduł `quick_actions`): szybkie akcje obiektu z procesem, danymi wejściowymi z rekordu i regułą widoczności.
- Narzędzie `builder_list_local_commands` (zakres `skills`): komendy lokalne administratora jako wpisy `cmd:<id>` do `builtin_tools` skilla (bez programu i argumentów, Budowniczy ich nie tworzy ani nie zmienia).
- Narzędzie `builder_user_access` (zakres `packages`, wymaga zarządzania użytkownikami): do czego użytkownik ma dostęp i dlaczego, ze stronami i szukaniem.

## 0.57.0 — 2026-12-24
- `builder_set_visibility` i `builder_share_with_users` obsługują foldery (scope i path).

## 0.52.0 — 2026-12-18
- `builder_get_schema(process)`: krok `loop_end` tylko zamyka pętlę. Dane pętli zawierają bieżący element, numer, indeks i liczbę przejść.
- Narzędzia `builder_list_comments` i `builder_add_comment` (komentarze elementów, moduł `comments`): w każdym zakresie budowania, dodają komentarz w imieniu użytkownika.

## 0.51.0 — 2026-12-15
- `builder_set_visibility` upublicznia zasób dopiero po upublicznieniu jego zależności. Nowe narzędzie `builder_share_with_users` (loginy) nadaje prywatnemu zasobowi dostęp wskazanym osobom (moduł `sharing`).

## 0.50.0 — 2026-12-15
- Schemat `process` opisuje krok `service_call` (wywołanie usługi bez AI, argumenty `call_params`).

## 0.49.0 — 2026-12-15
- `builder_add_image` (zdjęcie do biblioteki z pliku) i `builder_list_images` w każdym zakresie. Schemat `form` opisuje element `image` (`image_id`, `crop`, `width`).

## 0.48.0 — 2026-12-15
- `builder_create_trigger`: rodzaj `form` (formularz publiczny uruchamiający proces, `event_name` niepotrzebne).

## 0.47.0 — 2026-12-14
- Włączenie dostępności z zewnątrz wymaga włączonego mostu w Ustawieniach (`builder.bridge_off`).

## 0.46.0 — 2026-12-14
- `builder_set_trigger_external`: włącza albo wyłącza dostępność webhooka lub SOAP z zewnątrz (przez most). `builder_list_triggers` pokazuje `external`.

## 0.45.0 (2026-12-14)
- Narzędzia szablonów formularzy wymagają `form.use`.

## 0.44.0 — 2026-12-14
- Narzędzia do biblioteki formularzy (`builder_*_form_template`) i `builder_get_schema(form_template)`.

## 0.43.0 — 2026-12-14
- `builder_get_schema(process)`: zadanie manualne w torze agenta (asystent zadania).

## 0.42.0 — 2026-12-14
- `builder_get_schema(process)`: opis bramki z warunkami z danych (`edges.when`).

## 0.41.0 — 2026-12-14
- Zakres `objects`: `builder_list_related_lists` i `builder_save_related_list` (listy powiązane na widoku rekordu), opis w `builder_get_schema(object)`.

## 0.40.0

- Grupa narzędzi wbudowanych `graphics` w schemacie skilla (`builder_get_schema`, zapis skilla).

## 0.39.0

- Opis kategorii źródła wiedzy bez szablonów i reguł (jak w UI).

## 0.38.0 — 2026-12-08
- Opis startu: harmonogram jako zdarzenie (`builder_create_trigger` wymaga `event_name` także dla `schedule`), start z obiektu i pola rekordu w podprocesie.

## 0.37.0 — 2026-12-08
- Widoki list rekordów: `builder_list_views`, `builder_save_view`, `builder_delete_view`, opis w `builder_get_schema(object)`.

## 0.36.0 — 2026-12-08
- `builder_create_trigger` i `builder_list_triggers`: harmonogram z listą `processes`.

## 0.35.0

- `builder_get_about` (każdy zakres): wersja XBPM, właściciel praw i licencja.

## 0.34.0

- Opis konfiguracji wiedzy: własne kategorie i stały rodzaj źródła.

## 0.33.0 — 2026-12-07
- Wiedza: `builder_refresh_knowledge`.

## 0.32.0 — 2026-12-07
- Wiedza: źródło Confluence to adres z `config.flavor`.

## 0.31.0 — 2026-12-07
- Wiedza: `builder_browse_knowledge` (przeglądanie źródła), pozycje także dla katalogu.

## 0.30.0 — 2026-12-07
- Opis elementu `object` w schemacie procesu zamiast `object_form`.

## 0.29.0

- Wiedza: rodzaj confluence, ograniczone `config` (częstość, wariant, kategorie) i `builder_add_knowledge_links`. Dostęp przez MCP i odbiorców ustawia tylko człowiek.

## 0.28.0 — 2026-12-02
- `builder_list_ai_activity` (zakres processes, tylko odczyt): ostatnie zadania AI z dziennika (przebiegi i krótkie wywołania).

## 0.27.1 — 2026-12-02
- `builder_create_skill` i `builder_update_skill` przyjmują `abpm_data` (Dane z XBPM należą do skilla), schemat agenta mówi, że na agencie pole jest odrzucane.

## 0.27.0 — 2026-12-02
- Zakres `processes`: `builder_list_repair_cases`, `builder_get_repair_case`, `builder_resolve_repair_case` (decyzja człowieka w rozmowie z tymi samymi uprawnieniami i walidacją co zadania), `builder_get_schema(repair)`.

## 0.26.0 — 2026-12-01
- `builder_create_trigger` tworzy harmonogram (`kind` `schedule`, bez `event_name`, `config` `{cron, process_id, params}`), `builder_list_triggers` pokazuje cron i proces, `builder_get_schema(process)` mówi, że harmonogram to usługa, nie start procesu.

## 0.25.0 — 2026-12-01
- `builder_create_service` przyjmuje `broker` (usługa publikująca do Kafki albo RabbitMQ), operacje publikacji przez `builder_add_operation` (`protocol` `kafka` albo `amqp`).
- `builder_list_trigger_events` (dziennik zdarzeń usługi wyzwalającej z filtrem statusu) i `builder_replay_trigger_events` (ponowne przetworzenie nieudanych i bez odbiorcy).

## 0.24.0 — 2026-12-01
- Zakresy budowania pochodzą ze skilli agenta (`tools_for`, `is_guide` i `guide_prompt_for` dostają `ResolvedAgentSpec`). `builder_create_skill`/`builder_update_skill` przyjmują `builtin_tools` i `builder`, ale agent AI nie nadaje ani nie zmienia `builder` skilla, a `builder_create_agent`/`builder_update_agent` odmawiają zmiany zakresu budowania agenta przez dopięcie lub odpięcie takiego skilla (`builder.escalation`).

## 0.23.0 — 2026-11-30
- `builder_set_icon` w każdym zakresie: ikona elementu z pliku obrazu (PNG, JPEG, WebP, GIF do 256 KB) albo usunięcie ikony. Uprawnienie jak przy zmianie elementu, w trybie przewodnika tylko elementy rozmowy (test).

## 0.22.3 — 2026-11-28
- `builder_create_trigger` i `builder_list_triggers` znają rodzaj `soap` (odbiornik koperty SOAP, test).

## 0.22.2 — 2026-11-28
- Schemat agenta opisuje `abpm_data` (test).

## 0.22.1 — 2026-11-28
- `builder_query_records` maskuje pola poufne. Schemat obiektu opisuje `confidential`.

## 0.22.0 — 2026-11-28
- Usługi wyzwalające w zakresie `processes`: `builder_list_triggers`, `builder_create_trigger` (z opcjonalnym przykładem), `builder_set_trigger_sample`, w trybie przewodnika `builder_delete_trigger` (odmawia, gdy proces startuje z jej zdarzenia). Rejestr rozmowy: `trigger`.

## 0.21.9 — 2026-11-28
- Schemat operacji usługi opisuje `label` parametru.

## 0.21.8 — 2026-11-28
- Schemat procesu: publikacja z `result_update`, `result_missing` i statusem jako polem formularza typu `status`.

## 0.21.7 — 2026-11-28
- Schemat procesu: `field:<krok>.<pole>` także dla pól rekordu zapisanego krokiem `object_save`, źródło tylko z kroku osiągalnego przed krokiem (uwaga `source_unreachable`).

## 0.21.6 — 2026-11-28
- Schemat formularza opisuje klucz opcji ze sluga etykiety (np. duzy_klient), stały po zapisaniu. Schemat agenta: grupy `builtin_tools`, bez `web` przy `openai-compatible`.

## 0.21.5 — 2026-11-26
- Schemat agenta (`builder_get_schema`) wyjaśnia, kiedy wybrać wykonawcę `openai-compatible` (OpenHands, model lokalny albo inny dostawca).

## 0.21.4 — 2026-11-26
- Opis `record_match` i `record_match_fallback` z przykładem w narzędziach budowniczego.

## 0.21.3 — 2026-11-26
- Opis formularza: w trybie read_only każde pole musi mieć źródło.

## 0.21.2 — 2026-11-26
- Schemat procesu opisuje `object_form` kroku manual.

## 0.21.1 — 2026-11-26
- Schemat procesu opisuje procesy pomocnicze, `param_prompt` i `param_map`.

## 0.21.0 — 2026-11-26
- `builder_query_records` przyjmuje drzewo filtra (i dawną listę), opisy schematów procesu i strony opisują format `{op, items}`.

## 0.20.2 — 2026-11-26
- Schemat procesu opisuje `error_handling` i `error_process_id`.

## 0.20.1 — 2026-11-26
- Opis `result_search` mówi, do czego służy (wyszukiwarka Wyników).

## 0.20.0 — 2026-11-26
- Zakres `services`: `builder_import_mcp_servers` (domyślnie `dry_run` z podglądem, zapis tylko serwerów HTTP bez tokenów z pliku, stdio i tokeny odsyła do człowieka w `/config/mcp/import`, wlicza się do limitu zapisów, audyt `builder.mcp.import`) i `builder_export_mcp_servers` (bez sekretów). Uprawnienie `mcp.manage`. `builder_get_schema(mcp)` opisuje plik `mcpServers`.

## 0.19.0 — 2026-11-25
- Opisy schematów: krok `publish`, `record_keys`, źródła `input:`, `data:`, `tool:`, przykłady MOCK i działania wierszy stron. Test na obiektach scenariusza (zapis i odczyt rekordów).

## 0.18.0 - 2026-11-25
- Tryb przewodnika (`is_guide`, agent z wszystkimi zakresami): rejestr elementów rozmowy (`builder_session_items`, migracja 0043), strażnik `builder.not_owned` w narzędziach zmiany i publikacji, `builder_session_list`, narzędzia `builder_delete_*` (tylko elementy rozmowy, odmowa przy zależnościach, audyt `builder.<zasób>.delete`), fragment promptu przewodnika przez hak `RunManager.prompt_providers`.

## 0.17.0 - 2026-11-25
- Schemat agenta (`builder_get_schema`) opisuje `sub_agents` (do 10, bez cykli). Zapis agenta przez Budowniczego waliduje sub-agentów jak API.

## 0.16.0 — 2026-11-24
- `builder_publish_object` i `builder_publish_page`; `builder_update_object` i `builder_update_page` zapisują szkic, rekordy nieopublikowanego obiektu dają czytelny błąd.

## 0.15.0 — 2026-11-24
- `builder_update_process` zapisuje szkic, nowe `builder_publish_process` i `builder_list_process_versions`; aktor zapisu ustawia twórcę i edytującego.

## 0.14.0 — 2026-11-24
- Agent ma tylko skille: `builder_create_agent` odrzuca narzędzia, MCP i wiedzę wprost, `builder_create_skill` przyjmuje `mcp_tool_filter`; opis w `builder_get_schema(agent)`.

## 0.13.0 — 2026-11-24
- Opis opcji wyboru obiektu (etykiety, klucz z etykiety) w `builder_get_schema(object)`.

## 0.12.0 — 2026-11-24
- `ai_mode` opisany w `builder_get_schema(form)`.

## 0.11.0 — 2026-11-24
- Zakres `pages` (A23): `builder_list_pages`, `builder_get_page`, `builder_create_page`, `builder_update_page` oraz `builder_get_schema(page)` z przykładem strony (filtr, KPI, wykres, tabela, Customer 360).

## 0.10.0 — 2026-11-24
- Zakres `objects`: `builder_query_records` (tylko odczyt, ≤50) i `builder_save_record`; opis kroków `object_save`/`object_read` w `builder_get_schema(process)`.

## 0.9.1 — 2026-11-24
- `builder_get_schema(form)`: opis nowych ustawień pól (zakresy liczby, format daty, opcje `{label}` z kluczem z etykiety, `max_length`, `pattern`, AI z wskazówką).

## 0.9.0 — 2026-11-24
- Zakres `objects` (A22): `builder_list_objects`, `builder_get_object`, `builder_create_object`, `builder_update_object` oraz `builder_get_schema(object)`.

## 0.8.0 — 2026-11-24
- Przykład formularza opisuje tabelę stałą (`source=const` + `rows`).

## 0.7.0 — 2026-11-24
- Przykład formularza w `builder_get_schema(form)` pokazuje opcje kolumn tabeli (`align`, `format`, `width`) i wyglądu (`show_header`, `striped`, `compact`).

## 0.6.0 — 2026-11-24
- Wyniki zadań (W3): przykład formularza w `builder_get_schema(form)` (tabela i pole wiązane z krokiem agenta, krok `review` z `allow_reject=false`), odpowiedź `builder_create_process|update_process` ma `hints`: wskazówkę, gdy proces nie pokazuje wyniku człowiekowi formularzem w kroku `review`.

## 0.5.0 — 2026-11-24
- D1: limit 50 zapisów na przebieg (`builder.quota`), test odporności na wstrzykiwanie poleceń w danych; dokumentacja (AGENT.md, ARCHITECTURE.md).

## 0.4.0 — 2026-11-24
- B3–B5: skille i wiedza, agenci, procesy — `builder_create_*` / `builder_update_*` (pełna specyfikacja, walidacja Pydantic i serwisów modułów, błędy ze ścieżkami pól). Agent nie nadaje ani nie zmienia `AgentSpec.builder` (`builder.escalation`); aktualizacja tylko zasobów edytowalnych dla inicjatora (`get_for(edit=True)`); każda zmiana = nowa wersja. Proces: odpowiedź z `version`, `ready`, `issues`. Test wyjścia fazy B: usługa → skill → agent z narzędziem → proces `ready`.

## 0.3.0 — 2026-11-24
- B2: zakres `services` — `builder_create_service` (OpenAPI/Swagger/WSDL z tekstu lub URL, albo ręcznie z operacjami; SSRF jak w UI), `builder_add_operation`, `builder_update_operation`, `builder_test_service` (tylko `read_only`, wynik skrócony i zredagowany). Nieznane `credential_id` → błąd z listą dostępnych. Błędy walidacji wracają z listą „ścieżka: komunikat”. `builtins(sessionmaker, gateway)`.

## 0.2.0 — 2026-11-24
- B1: narzędzia odczytu per zakres (`builder_list_credentials|services|skills|agents|processes`, `builder_get_service|skill|agent|process`); uprawnienie inicjatora jak dla zapisu zakresu, widoczność jak w UI, wyniki przez `redact`, `limit ≤ 50`. Id poświadczenia usługi w polu `auth_id` (klucze `credential*` maskuje redakcja).

## 0.1.0 — 2026-11-23
- Szkielet: `builtins`, `tools_for`, helpery `actor_for` (uprawnienia inicjatora z przepustki) i `audit_write` (aktor `agent` + `run_id`).
- `builder_get_schema(kind)` — JSON Schema `agent`, `process`, `form`, `service_operation` + krótki przykład. Pozostałe narzędzia — faza B.

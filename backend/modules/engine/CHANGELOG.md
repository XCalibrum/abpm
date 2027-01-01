# CHANGELOG — A15 engine

## 0.67.1 (2027-01-01)
- `pg_index_ddl`: indeksy szukania jako polecenia SQL (skrypt zakładający bazę).

## 0.67.0 (2027-01-01)
- Zapis i odczyt rekordów obiektu zewnętrznego. Ślad po każdym zapisanym wierszu zostaje także wtedy, gdy krok kończy się błędem.

## 0.66.0 (2026-12-31)
- Krok usługi wywołuje środowisko z definicji albo ze zmiennej. Pusta zmienna zatrzymuje krok.

## 0.65.0 (2026-12-30)
- Przebieg z obcą treścią nie usuwa sam: krok „Wywołaj usługę” z operacją DELETE i prośby agentów o usunięcie dają zadanie właściciela procesu („Usuń” albo „Anuluj”, bez terminu), przebieg czeka i wznawia się po decyzji.

## 0.64.0 — 2026-12-30
- Wynik narzędzia MCP bez pola `data` jest dostępny w `tool:<krok>.<narzędzie>.<ścieżka>` (np. nowy plik z X-Reader).
- Agent bez odczytu plików, ale z serwerem MCP, dostaje ścieżki załączników dla narzędzi.

## 0.63.0 — 2026-12-29
- Oś czasu przebiegu podaje przy kroku model i wykonawcę, którzy go zrobili (`model`, `runtime`).

## 0.62.0 — 2026-12-28
- Port `step_program`: włączony program kompilatora wykonuje krok zamiast agenta.

## 0.61.0 — 2026-12-28
- Hak `task_hooks` po udanym kroku agenta (kompilator).

## 0.60.4
- Źródło startu przebiegu przenosi `depth` (ile działań agentów stoi nad przebiegiem), także do procesu obsługi błędu.

## 0.60.3 — 2026-12-27
- `run_loop_steps`: kroki przebiegów stojące w pętli (dla listy zadań).

## 0.60.2 — 2026-12-27
- `step_read` działa też w kopii agenta z `fork_self`.

## 0.60.1 — 2026-12-27
- Tabela ponad limit wierszy lub kolumn zatrzymuje krok z czytelnym powodem, także w polu niewymaganym. Element „Obiekt” mówi, że pokazuje tylko część rekordów (`total` w treści zadania i dopisek w wyniku kroku).

## 0.60.0 — 2026-12-27
- Krok „Wywołaj usługę” i krok agenta pytają człowieka, gdy bariera wstrzyma wywołanie (zadanie akceptacji „Dane spoza firmy”).
- Dane z `data:` i `tool:` nie dziedziczą potwierdzenia z akceptacji, która ich nie pokazała.
- Punkty kontrolne (`checkpoints.py`, `checkpoint_report.py`): przed przejściem przez linię agent z narzędziami tylko do odczytu sprawdza przebieg. Gałęzie równoległe czekają na siebie, w pętli każde przejście. Bez uwag proces idzie dalej sam, inaczej zadanie człowieka z poprawkami: przyjęcie wszystkich albo wybranych, dalej bez zmian albo odrzucenie całego procesu (jak przerwanie).
- Oś czasu: `waiting_at` i `corrected` przy zdarzeniach punktów, `waiting_checkpoint` przy przebiegu.

## 0.59.0 — 2026-12-27
- Oś czasu czyta kroki wszystkich gałęzi jednym zapytaniem.
- Duże dane nie giną po cichu. Twarde limity z czytelnym błędem (`structured.py`): jedna wartość (wynik usługi i skryptu, pole formularza, odpowiedź narzędzia) 1 mln znaków, cały stan przebiegu 10 mln, dane wejściowe budowane przez silnik 1 mln. Koniec ucinania wyników do 30 tys., pól i komórek do 2 tys., pola obiektu do 20 tys., danych wejściowych do 50 tys. i danych zdarzenia podprocesu do 30 tys.
- Pełna odpowiedź usługi wywołanej przez agenta zostaje dla mapowania `tool:`, także gdy agent dostał jej kawałek (port `mcp_gateway.RESULT_KEEPERS`, tabela `process_excerpt_texts`). Starsze powtórzenia tej samej operacji tracą miejsce jako pierwsze, ostatnie wywołanie każdej operacji zostaje zawsze.
- AI wypełniająca pola widzi do 200 tys. znaków wyników (było 12 tys.). Ponad to: pole z kroku dostaje jego wynik w całości, inaczej publikacja kończy się błędem, a w formularzu człowieka pole zostaje puste. Parametry podprocesu budowane przez AI: ponad limit czytelny błąd.
- Lista przebiegów, powiązania rekordu i pamięć przebiegów agenta nie wczytują stanu. Lista pokazuje pierwsze 2000 znaków danych wejściowych.
- `POST /api/process-runs` przyjmuje dane wejściowe do 1 mln znaków (było 50 tys.), więc start z wiedzą z dawnego przebiegu o dużych wynikach działa.
- Blok `abpm-data` ponad limit zostaje w tekście wyniku zamiast znikać. Błąd danych w bramce idzie ścieżką błędu z komunikatem.
- Oś czasu przebiegu (`/timeline`) przyjmuje `since` (znacznik `cursor` z poprzedniej odpowiedzi) i oddaje same zmiany. Bez `since` odpowiedź jest jak dotąd, z polami `cursor` i `final`.
- Szukanie w przebiegach przy dużych danych: indeks trójek znaków (`search.py`, migracja `0123`, FTS5 w SQLite, `pg_trgm` w PostgreSQL). Rzadka fraza nie przegląda już wszystkich kroków. Polskie litery znajdują się bez względu na wielkość.
- `agent_runs_search` filtruje słowa w bazie przed limitem, więc starsze pasujące kroki nie giną za 500 najnowszymi.

## 0.58.0 — 2026-12-26
- Tysiące przebiegów budzonych naraz nie wyczerpują puli połączeń: przebiegi pracują w kolejce (`seats.py`), czekanie na agenta nie zajmuje miejsca. Wcześniej część kończyła się błędem.
- Zegar ustawia „w toku” porcjami i od razu z dzierżawą węzła.
- Gałąź czekająca na miejsce dla agenta oddaje miejsce w kolejce silnika, więc wiele gałęzi się nie zakleszcza.
- Czekający na blokadę i na gałęzie szukani w SQL, bez wczytywania wszystkich czekających przebiegów.
- Indeksy listy i cyklu silnika (migracja `0122`). Lista przebiegów zwykłego konta idzie po indeksach właściciela.

## 0.57.0 — 2026-12-26
- Skróconą treść (dane wejściowe, wyniki kroków, poprzednią wersję, uwagi) agent doczytuje w całości narzędziem `step_read` (`excerpts.py`, migracja `0121`). Oznaczenie w poleceniu mówi, jak. Narzędzie dostaje tylko przebieg kroku lub bramki, któremu coś skrócono, i widzi tylko to, co trafiło do jego polecenia.
- Asystent zadania manualnego dostaje oznaczenie skrócenia i pełne treści do czytania (`task_read`).
- Agent przez API bez narzędzi działa jak dotąd (samo „skrócone”).
- `step_read` nie trafia do danych `tool:` kroku.

## 0.56.0 — 2026-12-26
- `run_access` oddaje zapytanie SQL, nowe `run_name_column`: lista zadań filtruje i szuka w bazie.

## 0.55.0 — 2026-12-26
- Bramka „wszystkimi naraz”: warunek osobno dla każdej gałęzi (z danych albo słowny dla AI, jedno pytanie o wszystkie). Niespełniona gałąź nie rusza, bez żadnej przebieg idzie za „Połącz”.

## 0.54.0 — 2026-12-26
- Usunięty „Wynik z dowodem” (`Step.proof`, `proving.py`). Migracja `0119` usuwa kolumnę wyroku.

## 0.53.0 — 2026-12-26
- Krok „Wywołaj usługę” czeka na skutek z poczekalni (`holds.py`, faza `effect`, port `Holds`), a wznawia go `wake_effect`. Wynik niepewny ustawia `waiting_human`, zatrzymanie jest zwykłym błędem kroku.
- Przerwany albo nieudany przebieg zatrzymuje swoje czekające skutki w tej samej transakcji. `waiting_effect` w odpowiedzi, `Engine.check_usable` jest publiczne.
- Wywołanie agenta odłożone do poczekalni nie liczy się bramkom jako udane.
- Krok „Wynik z dowodem” (`Step.proof`, `proving.py`): zasada w poleceniu, sprawdzenie odpowiedzi ze źródłami i najwyżej jedna poprawka w tej samej sesji. Proces się nie zatrzymuje.
- Wyrok w `StepRun.proof` (migracja `0118`), w szczegółach przebiegu i na osi czasu. Niepotwierdzone wartości są oznaczone w akceptacji i w poleceniach następnych agentów. Tekst wyniku zostaje bez zmian.
- Krok bez pola działa jak dotąd, łącznie z treścią polecenia.
- Poprawka dostaje tylko narzędzia odczytu, więc nie powtórzy zapisu z pierwszej tury.

## 0.52.0 — 2026-12-26
- Pochodzenie danych w przebiegu (`provenance.py`, `state.taint`): etykieta wejścia, kroków i pól, przekazywana do agentów, gałęzi, podprocesów i zapisanych rekordów. `source.origin` podaje dokładniejsze pochodzenie startu.
- Krok „Wywołaj usługę” zgłasza argumenty z etykietami obserwatorowi A46.
- Przebiegi próbne (bliźniak, A43): kolumna `process_runs.world_id` (migracja `0113`), `worlds.py` z portem `Worlds`, listą dozwolonych kroków (`step_problem`), wirtualnym zegarem (`settle_world`) i zamykaniem świata po odmowie (`close_world`, `stop_world`, `delete_world`).
- Przebieg próbny nie trafia na listy, do próbek danych, historii agenta, powiązań rekordów, asystenta napraw ani wyników zadań. Widać go tylko przez moduł `twin`.
- Czas kroków i terminy liczy `world.now()`. W zwykłym przebiegu to dalej zwykły zegar.

## Niewydane
- Krok „Wywołaj usługę” podaje rekord kroku do `ServiceGateway.call`, więc skutek w dzienniku (A41) ma swój krok.
- Limit tokenów w AI ścieżki systemowej (pola formularza, parametry podprocesu): krok kończy się błędem z powodem, a nie idzie dalej na pustej wartości. Zużycie liczy się właścicielowi przebiegu. Podsumowanie i opis wyniku są wtedy pomijane.
- Krok „Skrypt” (`script`): Starlark w osobnym procesie z limitem 10 s, bez agenta i tokenów (`app/core/script.py`).
- Start procesu: stałe z `trigger.params` to wartości domyślne przy starcie (przy `event` dokłada je zdarzenie), parametr „Plik” (sprawdzenie prawa do pliku, plik w `attachments/` agenta), `files` w `POST /api/process-runs`.

## 0.51.0 — 2026-12-24
- Zakres narzędzi kroku: znacznik `BRAK_NARZEDZI`, jedna próba z pełnym zakresem w tej samej sesji albo błąd kroku.

## 0.50.0 — 2026-12-23
- Szczegóły przebiegu mają `branches`, `rolled_back`, `lost_race` i `waiting_lock`, oś czasu obejmuje kroki gałęzi (`branch`, `run_id`). Anulowana gałąź nie dopisze już rekordu po cofnięciu transakcji.
- Rozgałęzienie równoległe (kroki `fork` i `join`): każda gałąź to przebieg potomny (`parent_run_id`, `branch_of`, `branch_name`), przebieg nadrzędny czeka na kroku „Rozdziel”. Tryb `all` (błąd gałęzi anuluje pozostałe i kończy krok błędem) i `first` (pierwsza udana, reszta anulowana). Ustawienie `processes.max_parallel_branches` (domyślnie 5). Lista przebiegów pokazuje tylko przebiegi główne. Migracja 0104.
- Transakcja na rozgałęzieniu (`fork.transaction`): blokady rekordów do „Połącz”, czekanie bez zajmowania wątku, limit czasu i wykrywanie zakleszczeń na ścieżkę błędu, dziennik cofania i rollback (także przy anulowaniu i po restarcie). Migracja 0105.
- Wznawianie od wybranego kroku (`resume` z `from_step`, także po sukcesie, dalsze kroki zostają jako unieważnione) i punkt zatrzymania (`stop_at` przy starcie i wznowieniu, status `paused`, `POST /{id}/continue`). Wznowiona gałąź otwiera przebieg nadrzędny. Powtórzony zapis do obiektu aktualizuje rekord utworzony wcześniej przez przebieg.

## Niewydane
- Krok manual: `ack` (zadanie do odhaczenia), `notify`, przydział z danych przebiegu (`assignees.sources`, np. parametr typu „Użytkownik” albo „Grupa”) i `assignees.split` (osobne zadanie dla każdej osoby i członka grupy, krok czeka na wszystkie, wynik wymienia odpowiedzi). Tytuł i treść zadania przyjmują wstawki `{input:…}`, `{field:…}`, `{data:…}`. Brak istniejących odbiorców kończy krok błędem.
- Źródło startu `record_trigger` (wyzwalacz rekordu A34, etykieta = nazwa wyzwalacza).
- Komunikaty widoczne dla użytkownika: koncept „Pool” zastąpiony „Agent” (komunikat porażki kroku rekordu bez agenta: „To zadanie nie ma agenta.”).

## 0.49.0 — 2026-12-20
- Procesy rekordu stronami i bez migawek: `GET /api/process-runs/by-record` zwraca `{items, total}` (`limit`, `offset`, `process_id`), `/by-record/summary` zbiera przebiegi per proces, `/by-record/{id}/snapshot` czyta stan rekordu przy starcie na żądanie. `links.for_record` (narzędzie MCP) bez zmian.

## 0.48.0 — 2026-12-19
- Przebieg z aplikacji (`app`), gdy proces ma kanał z „Pokaż wynik od razu”: krok agenta tuż przed końcem dostaje prośbę o sam wynik, bez podsumowania (wynik trafia wprost do aplikacji, na pulpicie wklejany).

## 0.47.0 — 2026-12-18
- Nowe pętle udostępniają bieżący element, numer, indeks i liczbę przejść bez konfiguracji liczników. Istniejące pętle z `loop_check` zachowują dotychczasowe dane wynikowe.

## 0.46.0 — 2026-12-18
- Źródło startu `app` (aplikacja zewnętrzna, etykieta = nazwa aplikacji). Eksport `visibility` w publicznym API.

## 0.45.0 — 2026-12-18
- Kroki agenta i usługi przy wykonaniu sprawdzają, czy właściciel procesu nadal widzi agenta i usługę (zmiana widoczności po zapisie procesu). `GET /api/process-runs/by-record`: tylko przebiegi własne i procesów, które oglądający widzi.

## 0.44.0 — 2026-12-15
- Krok `service_call` („Wywołaj usługę”): silnik wywołuje operację usługi (A07) bez agenta, argumenty ze źródeł kroku (`call_params`), odpowiedź w `tool:` i `data:`. Status poza 2xx i błąd połączenia idą ścieżką błędu. Przykładowa odpowiedź operacji w podglądzie kroku (`step-samples`).

## 0.43.1 — 2026-12-14
- `Engine.run_names`: nazwy procesów dla listy zadań.

## 0.43.0 — 2026-12-14
- Zadanie manualne w torze agenta dostaje asystenta i kontekst z wcześniejszych kroków.

## 0.42.0 — 2026-12-14
- Bramka z warunkami z danych rozstrzyga bez agenta: pierwsza pasująca gałąź, inaczej „w pozostałych przypadkach”, a bez niej błąd kroku. Krok zapisuje sprawdzone wartości.

## 0.41.0 — 2026-12-14
- `POST /api/process-runs/bulk`: jeden przebieg na każdy rekord (najwyżej 100), tylko procesy niewymagające innych danych. Błąd jednego rekordu nie zatrzymuje pozostałych.

## 0.40.0 (2026-12-13)
- Dostęp do przebiegów procesów (OWASP API1): lista, szczegóły, oś czasu, przerwanie, wznowienie, odrzucenie, ponowienie i usunięcie tylko dla osoby, która przebieg uruchomiła, właściciela procesu i administratora (audytor tylko czyta). Cudzy przebieg = 404 (`visibility.py`, test `test_run_visibility.py`).

## 0.39.0 — 2026-12-09
- Procesy uruchomione z rekordem: tabela `process_run_records` (parametr `record`, rekord dołączony przy starcie, rekord założony albo zmieniony przez krok „Zapis do obiektu”) z migawką danych rekordu z chwili powiązania (poufne zamaskowane). `GET /api/process-runs/by-record` (lista powiązana w widoku rekordu) i narzędzie MCP `record_runs` dla agentów z danymi z XBPM.

## 0.38.0 — 2026-12-08
- Parametr `record` przyjmuje pola zamiast id: rekord powstaje przy starcie (przy starcie ręcznym i z czatu wymaga `object.manage`). Podproces przekazuje rekord albo jego pola, także zbudowane przez AI.

## 0.37.0 — 2026-12-08
- Start procesu: parametr `record` trafia do agentów jako treść rekordu, `records` dołącza rekordy do danych wejściowych.

## 0.36.1 — 2026-12-08
- Pytania do AI (pola formularza, treści informacyjne, parametry podprocesu) idą bez otwartej transakcji. Wcześniej SQLite stał zablokowany do zapisu, każde pytanie czekało 30 s na wpis w dzienniku i go gubiło, a anulowanie przebiegu nie przechodziło. Przebieg anulowany w trakcie pytania zostaje anulowany.

## 0.36.0 — 2026-12-07
- Rekordy elementów „Obiekt” dla instancji (warunki albo krok odczytu), poprawki i audyt osobno dla każdego elementu. Pusta wartość warunku zatrzymuje krok.

## 0.35.0 — 2026-12-02
- Wznowienie nieudanego przebiegu od kroku z błędem z poprawionymi danymi: `POST /process-runs/{id}/resume` przyjmuje `fixes` (ścieżka źródła `input:` → wartość, ma pierwszeństwo przed parametrami i zdarzeniem) i `note` (wskazówka dla agenta). Wcześniejsze kroki nie są powtarzane. Limit 5 wznowień przez asystenta napraw.
- `POST /process-runs/{id}/discard`: odrzucenie przebiegu po błędzie (status `cancelled`, powód w `error`).
- `Engine.failure_hooks` (hak awarii dla asystenta napraw), pole `repair` w przebiegu.

## 0.34.0 — 2026-12-01
- Praca AI w przebiegu (pola AI podglądu i zadania manualnego, teksty informacyjne AI, streszczenie startu, parametry podprocesu) idzie przez `complete(purpose="process")`, czyli model „AI poola systemowego” (test). Podpowiedzi w edytorze zostają przy Asystencie AI.

## 0.33.0 — 2026-11-28
- `POST /api/forms/assist-text` (`instruction`, `text`, `format`): nowy tekst pola, nic nie jest zapisywane. Pusta odpowiedź AI daje 422 `runs.assist_failed`.

## 0.32.1 — 2026-11-28
- Wynik kroku „Odczytaj z obiektu” (tekst dla agentów) pokazuje pola poufne jako `[POUFNE]`.

## 0.32.0 — 2026-11-28
- „Publikuj wynik”: status z pierwszego pola formularza typu `status` (etykieta opcji), gdy `result_status` jest puste. Aktualizacja wcześniejszego wyniku według `result_update`/`result_missing`.

## 0.31.0 — 2026-11-28
- Krok „Zapisz do obiektu” zostawia pola zapisanego rekordu (ostatniego przy wielu wierszach) w `values[krok]`, więc dalsze kroki biorą je przez `field:krok.pole` tak jak pola formularza.

## 0.30.0 — 2026-11-26
- Zapis z regułami dopasowania: reguły po kolei (pusta wartość warunku = brak trafień), akcje dla jednego i kilku trafień, na końcu dodanie, pominięcie albo błąd. Wynik kroku mówi, która reguła trafiła („Dopasowanie: reguła 1: 2, bez trafień: 1 (dodano)”), szczegóły per wiersz w stanie przebiegu (`matches`) i w audycie `object_record.match`.

## 0.29.0 — 2026-11-26
- Narzędzie MCP `agent_runs_search` (`history.py`, rejestracja w `app/wiring.py`): agent z pamięcią (`remember`) przeszukuje wyniki swojej pracy w procesach (data, proces, krok, status, wynik, link do przebiegu), tylko przebiegi użytkownika, w którego imieniu pracuje (administrator wszystkie). Dzięki temu w czacie odpowiada na pytania typu „jakie faktury dziś sprawdziłeś?”. `requires` += A08.

## 0.28.0 — 2026-11-26
- Formularz obiektu w zadaniu manualnym: rekordy kroku odczytu (`st.records`) albo rekord po kluczu trafiają do zadania (`prefill["$object"]`), poprawki człowieka zapisują się w rekordach (gdy `save`) z audytem `object_record.correct` (kto, stare i nowe wartości) i idą dalej jako tabela w wyniku kroku.

## 0.27.0 — 2026-11-26
- Parametry podprocesu: źródła z `param_map`, resztę buduje jednorazowe zapytanie do AI według schematu `inputs` i opisów pól (`help`), z rolą agenta toru poprzedniego kroku jako kontekstem, wynik sprawdza walidacja parametrów. Proces ze startem `process` nie startuje ręcznie ani z czatu (`engine.process_only`, 409).

## 0.26.1 — 2026-11-26
- Krok `object_read` wykonuje drzewo filtra, źródła wartości rozwiązywane w każdym warunku.

## 0.26.0 — 2026-11-26
- Obsługa błędów według procesu: własny proces, brak albo ustawienie systemowe. Błąd w obsłudze błędu nadal nie uruchamia jej ponownie.

## 0.25.0 — 2026-11-25
- `POST /api/process-runs/{id}/retry`: nowy przebieg tego samego procesu z tym samym zdarzeniem i wejściem. Źródła `system:run_id` i `system:process_id`. Procesy scenariusza kończą ścieżki błędu zadaniem „Ponów wysyłkę” (powód, żądanie).

## 0.24.0 — 2026-11-25
- Źródła `tpl:` (tekst z wstawkami `{źródło}`), `row:#` (numer wiersza), `system:error_message`, pomijanie wiersza przy pustym polu (`record_skip_empty`), liczby i obiekty w polach tekstowych jako tekst (po redakcji), podproces dostaje dane zdarzenia rodzica.

## 0.23.0 — 2026-11-25
- `GET /api/process-runs/step-samples`: próbka danych kroku do drzewa pól w edytorze (ostatni przebieg albo odpowiedzi MOCK narzędzi agenta).

## 0.22.0 — 2026-11-25
- `_at_publish`: zapis wyniku do „Wyników zadań” bez czekania na człowieka (także na ścieżce błędu). Dane strukturalne (`structured.py`): blok `abpm-data` agenta (`state.data`) i surowe odpowiedzi narzędzi z oznaczeniem MOCK (`state.tools`, z RunEvent). Pola formularza czytają `source=input`, `part=data` i `part=tool_response` po ścieżce, wartości w kształcie typu pola (status, kwota, dane, JSON, tabela z listy).

## 0.21.0 — 2026-11-25
- Źródła kroków obiektowych po ścieżce z JSON zdarzenia: `input:customer.company.companyNumber`, tablica jako `record_rows: input:...`, zagnieżdżone `row:a.b`. Pełny JSON zdarzenia w `state.event`.

## 0.20.0 — 2026-11-25
- Krok „Zapisz do obiektu” w trybie upsert dopasowuje rekord po `record_key`, a potem po `record_keys` (pierwszy trafiony aktualizuje).

## 0.19.0 — 2026-11-25
- Usunięto publiczny formularz (`/api/public/processes/...`). Źródło `web_form` zostaje dla starych przebiegów.

## 0.18.0 — 2026-11-24
- Start przebiegu, proces błędu i formularz publiczny biorą opublikowaną wersję procesu (409 `processes.not_published`).

## 0.17.0 — 2026-11-24
- `POST /api/forms/suggest-field`: AI przygotowuje pole formularza z opisu słowami (zwalidowane przez `FormField`, błędy jako czytelny komunikat, nic nie jest zapisywane).

## 0.16.0 — 2026-11-24
- `GET /api/process-runs/{id}/timeline`: zdarzenia kroków w kolejności wykonania (runda, czasy, wynik i uwaga bez sekretów, przejście krawędzią next/rework/error). Bez zmian w formacie `ProcessRun.state`.

## 0.15.0 — 2026-11-24
- Wykonanie kroków `object_save` (create, upsert po polu unikalnym, wiele rekordów z tabeli) i `object_read` (wynik jako tabela `abpm-table`); błąd walidacji kończy krok czytelnym komunikatem i nic nie zapisuje. Wymaga A22.

## 0.14.0 — 2026-11-24
- Pole tabeli ze źródłem „stała” dostaje wiersze z definicji formularza (prefill zadania).

## 0.13.0 — 2026-11-24
- `POST /process-runs/suggest-form`: AI proponuje formularz widoku dla kroku „Podgląd i akceptacja” (walidacja `Form`, wiązania z nieistniejącymi krokami czyszczone). Pole „wynik” (`part=summary`) nie zawiera bloku `abpm-table`.

## 0.12.0 — 2026-11-24
- Krok „Podgląd i akceptacja” zapisuje wynik w „Wynikach zadań” (A16 `record_result`) po zatwierdzeniu. Polecenie kroku agenta dostaje wymóg zwrócenia tabeli (blok `abpm-table` z kluczami kolumn), gdy późniejszy formularz bierze z niego pole `table`.

## 0.11.0 — 2026-11-23
- Blok `abpm-table` z wyniku agenta (`protocol.parse_table`), prefill zadań manualnych, wartości zadań (`state.values`) do wiązania pól `part=field`, błąd kroku przy wymaganej, błędnej tabeli.

## 0.10.0 — 2026-11-23
- Przewód „gdy błąd” z kroku (limit `max_rounds` na krok), pola podglądu `source=system` (dane błędu/przebiegu), domyślny proces obsługi błędów jako nowy przebieg (`source.kind=error`, ochrona przed pętlą, audyt `run.error_handler_failed`).

## 0.9.0 — 2026-11-23
- Odrzucenie podglądu z drogą `rework` wraca do kroku z uwagami: powód + wartości pól edytowalnych (limit `max_rounds`, potem błąd kroku); `allow_reject` do zadania; podproces bez limitu czasu.

## 0.8.0 — 2026-11-24
- Źródło startu przebiegu (`state.source`: manual/chat/event/schedule/web_form/subprocess + opis) w audycie i w API; publiczny formularz `GET /api/public/processes/{slug}` i `POST …/runs` (bez logowania, limit 10/min na IP, `Idempotency-Key`, odpowiedź tylko z numerem zgłoszenia).

## 0.7.0 — 2026-11-24
- Parametry wejściowe procesu (`spec.inputs`): wartości przy starcie (`values`) są walidowane i trafiają do agentów jako blok „Parametry procesu”; bloczek startowy może nieść domyślne `params`.

## 0.6.0 — 2026-11-24
- Krok `review` („Podgląd i akceptacja”): wypełnianie pól z wyników poprzednich kroków, AI przy polach `ai` (brak pewności → „wymaga decyzji”); zaakceptowane wartości stają się wynikiem kroku, odrzucenie = błąd kroku. Human: zadanie `review` (`prefill`, `undecided`), migracja 0020.

## 0.5.0 — 2026-11-24
- Szczegóły przebiegu: `metrics` w każdym kroku i suma przebiegu.

## 0.4.0 — 2026-11-24
- Krok „Uruchom proces” (`subprocess`): podproces w migawce bieżącej wersji, wynik trafia do kroku nadrzędnego; błąd/limit czasu → ścieżka błędu; anulowanie rodzica anuluje podproces; blokada rekurencji i cykli (walidacja + `lineage`).
- Usuwanie przebiegów: `DELETE /process-runs/{id}`, `POST /process-runs/delete` (tylko zakończone, 409 dla trwających, audyt).

## 0.3.0 — 2026-11-24
- Podsumowanie przebiegu (`summary`, migracja 0018): podane przy starcie albo generowane przez AI z danych wejściowych (przy porażce — pierwsza linia).

## 0.2.0 — 2026-11-23
- Wznawianie: `POST /api/process-runs/{id}/resume` (przerwany/nieudany przebieg wraca do bieżącego kroku; agent dostaje swoją sesję CLI `--resume` i katalog roboczy). Po restarcie serwera przebiegi „w toku” wznawiają się same (najwyżej 10 razy bez ukończonego kroku), zamiast kończyć się błędem.

## 0.1.1 — 2026-11-23
- `GET /api/process-runs`: stronicowanie (`limit`, `offset`), filtr `status` (lista po przecinku), `q` (fragment nazwy); odpowiedź ma `total`.

## 0.1.0 — 2026-11-23
- Pierwsza wersja: przebieg procesu z migawką definicji; kroki zadanie / zadanie manualne / bramka / oczekiwanie / koniec; pytanie agenta, akceptacja, droga „gdy odrzucone”, limit poprawek z decyzją człowieka; ścieżka błędu; wznowienie po odpowiedzi człowieka i po upływie czasu; przerwanie.

- Szukanie przebiegów (`q`): wiele słów, każde w nazwie, danych wejściowych, podsumowaniu, błędzie, id albo tytule i wyniku kroku.

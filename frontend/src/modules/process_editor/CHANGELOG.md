# CHANGELOG — F06 process_editor

## 0.69.0 (2027-01-02)
- Styl schematu procesu w trybie fotorealistycznym ma zdjęcie w tle płótna (w ciemnym motywie Standard i Neutral tylko jako delikatna faktura).

## 0.68.0 (2027-01-02)
- Zadanie agenta: sekcja „Wskazane elementy XBPM” z wyborem w oknie (`ElementRefsField`).

## 0.67.1 (2027-01-01)
- Krok „Skrypt” używa wspólnego `CodeEditor`. Operacja z zapytaniem w kroku „Wywołaj usługę” ma samą nazwę, bez metody HTTP.

## 0.67.0 (2026-12-31)
- Krok „Skrypt”: edytor kodu (numery linii, kolory, podpowiedzi, sprawdzanie w locie, formatowanie) i sekcja „Próba”. Opis Starlarka pod ikoną (i).

## 0.65.0 (2026-12-31)
- Trzy nowe style schematu: wulkaniczny (lawa i żar), wodny (fale, bąbelki, plusk) i ziemny (piasek, skały, błoto). Cechy stylów w `canvasThemes.ts`.

## 0.64.2 (2026-12-31)
- Właściwości procesu: zwijane sekcje „Podstawowe informacje” i „Konfiguracja”.

## 0.64.1 (2026-12-31)
- Bloczek startowy: zakładki „Układ pól” i „Wartości” zamiast przełącznika „Dane / Pola”. Gdy są zakładki, „Układ pól” to sam edytor, bez podglądu.

## 0.64.0 (2026-12-31)
- Podgląd przebiegu: smuga biegnąca po przewodzie do kroków z wybranej chwili, bez minimapy.

## 0.63.0 (2026-12-31)
- Krok „Wywołaj usługę”: wybór środowiska (domyślne, wskazane albo ze zmiennej).

## 0.62.0 (2026-12-30)
- Pole „Asystent zadania” zniknęło z kroku: agenta wybiera się w czacie, a agent toru jest wybrany domyślnie.

## 0.61.1 (2026-12-29)
- Edytor procesu z własnym asystentem chowa ośmiornicę ekranu.

## 0.61.0 (2026-12-29)
- `ProcessCanvas` przyjmuje `timing`: czas i udział na karcie kroku, czekanie na przewodzie, modele w nagłówku puli.

## 0.60.0 (2026-12-29)
- Układ poziomy z ustawienia `ui.canvas_direction`: pule jako pasy, kroki w prawo, paski przewijania w kolorach stylu.

## 0.59.0 (2026-12-29)
- Style schematu procesu z ustawienia `ui.canvas_style`: standard, neutral, neurolink.

## 0.58.0 (2026-12-28)
- Podwidok „Kompilator”: programy liczące w cieniu i ich wyniki.

## 0.57.0 — 2026-12-27
- Punkty kontrolne na schemacie: linia przez wszystkie poole z kółkami na przecięciach, dodawanie z palety (klik albo przeciągnięcie), przesuwanie wskaźnikiem i strzałkami, usuwanie z cofnięciem, podwidok ustawień `/processes/:processId/checkpoints/:checkpointId`. Układ stawia kroki pod linią niżej.

## 0.56.0 — 2026-12-27
- `startableProcessSource`: wybór procesu do ręcznego uruchomienia.

## 0.55.0 — 2026-12-27
- Podgląd przebiegu na schemacie: gdy wybrane albo trwające kroki są poza ekranem, widok do nich podjeżdża. Wygaszanie strzałek jest płynne.
- Wybór agenta w torze i w kroku manualnym, procesu obsługi błędów, podprocesu i zdarzenia startowego to okna z szukaniem i stronami zamiast całej listy.

## 0.54.0 — 2026-12-26
- Bramka „wszystkimi naraz”: w każdej gałęzi „Zawsze”, „Rozstrzyga AI” albo „Warunki z danych”, warunek widoczny na strzałce.
- Gałęzie bramki to osobne sekcje w kolorze swojej strzałki.

## 0.53.0 — 2026-12-26
- Usunięty przełącznik „Wynik z dowodem”.

## 0.52.0 — 2026-12-26
- Praca agenta nie przerysowuje schematu: paleta zostaje zablokowana, widok rusza się tylko przy zmianie kroków, plakietka z ośmiornicą i klepsydrą.
- W nagłówku edytora ikona agenta, który zmienia proces rozmową, z wyborem agenta (ten sam układ co przy zadaniu).

## 0.51.0 — 2026-12-26
- Raport „Przewidywalne decyzje” (`/processes/:id/autonomy`, wejście z nagłówka edytora): zgodność przewidywań z decyzjami na bieżąco i wstecz, znacznik „Zawsze człowiek” przy kroku.
- Przełącznik „Wysyłaj od razu, bez poczekalni” w kroku „Wywołaj usługę” i, w widoku zaawansowanym, w kroku agenta (`skip_hold`).
- Jedna „Bramka” w palecie, w jej ustawieniach wybór: jedną drogą (warunek) albo wszystkimi naraz (dawne „Rozdziel”).
- „Połącz” wstawia, przesuwa i usuwa system (`joins.ts`): stoi tam, gdzie gałęzie się schodzą. Nie ma go w palecie ani kosza.
- Droga „gdy odrzucone” (kotwica, przewód, linia łączenia) jest żółta, „gdy błąd” zostaje czerwona.
- Zapis procesu i komunikat o konflikcie na wspólnych `useVersioned` i `SyncNotice` z modułu presence.

## 0.50.0 — 2026-12-26
- Lista procesów stronicowana na serwerze, filtry: element startowy, zadania dla ludzi, opublikowany, agent. Dodatkowe kolumny tabeli.
- Znacznik „X edytuje”. Zapis z nieaktualnej wersji pokazuje wybór (wczytaj nową wersję albo zapisz mimo to, na świeżej wersji). Zmiany innych widać od razu, gdy na ekranie nic nie zmieniono, a przy zmianach tylko informacja.

## 0.49.0 — 2026-12-25
- Ośmiornica w prawym dolnym rogu edytora: czat z agentem, który zmienia szkic na oczach użytkownika. Zmienione kroki są wyróżnione, zmiany można cofnąć, a edycja czeka, dopóki agent pracuje. Widoczna tylko, gdy istnieje agent z pełnym zakresem budowania w XBPM.

## 0.48.0 — 2026-12-24
- Doktor procesów: ikona na liście i podwidok z diagnozą.

## Niewydane
- Krok „Skrypt” w edytorze i skrypt w diagnozie Doktora.
- Bramka równoległa: bloczki „Rozdziel” i „Połącz” (dodanie „Rozdziel” od razu daje parę, krok pod nim to nowa gałąź), przełącznik nad „Połącz” (wszystkie gałęzie albo pierwsza), nazwy gałęzi, transakcja z limitem czekania i ostrzeżeniem o efektach, których nie da się cofnąć.
- Bloczek startowy: parametry w zakładkach „Dane” (stałe wartości, bez wymagania) i „Pola”.
- Krok „Koniec pętli” tylko zamyka pętlę, bez opcji „Licz zgodne przejścia”.
- Podwidok „Dostępny w aplikacjach” (`/processes/:id/channels`, ikona w nagłówku edytora): pulpit, poczta, Salesforce, parametr na tekst, mapowanie poczty, wynik od razu.
- Podwidok „Dostępny w aplikacjach” respektuje globalne przełączniki integracji (Ustawienia, Integracje): wyłączony kanał nie jest wybierany, ikona w nagłówku znika, gdy wyłączone są wszystkie trzy.
- Etykiety i komunikaty: koncept „Pool” zastąpiony w interfejsie „Agent” (nazwy torów, menu „＋”, ustawienia AI, komunikaty walidacji, pusty stan). Ścieżka systemowa i ścieżka błędu zachowują nazwy. Model danych, API i zapisany JSON bez zmian.
- Podwidok „Nowy agent”: nazwa poola pochodzi z wybranego agenta (pole „Nazwa agenta” usunięte), selector agenta ma etykietę „Wybrany agent”, opis agenta w podpowiedzi po najechaniu (opcje listy wyboru oraz nagłówek poola na kanwie — `description` w `PoolOut`).

## 0.47.0 — 2026-12-24
- Formularz zadania: „Narzędzia w tym kroku” (okno z szukaniem i stronami), pole „Na czym się skupić”.

## 0.46.0 — 2026-12-16
- Bloczek startowy: rodzaj „Z formularza” z odnośnikiem do nowej usługi wyzwalającej „Formularz”.

## 0.45.0 — 2026-12-15
- Krok „Wywołaj usługę”: wybór usługi i operacji (okno z szukaniem), argumenty z definicji operacji (parametry i pola ciała, wymagane z gwiazdką) ze źródłem z procesu.

## 0.44.0 — 2026-12-14
- Kreator zadania manualnego: „Z formularzy” dokłada pola z biblioteki (bez tych, które krok już ma).

## 0.43.0 — 2026-12-14
- Zadanie manualne w torze agenta (asystent): przeciągnięcie, menu „+”, wybór w kroku, oznaczenie na kanwie.

## 0.42.0 — 2026-12-14
- Bramka: „Rozstrzyga AI” albo „Warunki z danych” (wartość z wcześniejszego kroku, porównanie, oczekiwana wartość), warunek widoczny na strzałce.

## 0.41.0 — 2026-12-08
- Opis procesu w edytorze WYSIWYG, także przy tworzeniu.

## 0.40.0 — 2026-12-08
- Bloczek startowy: „Z obiektu” z podglądem formularza obiektu, bez osobnej zakładki harmonogramu. Podproces: cały rekord albo pola obiektu.

## 0.39.0 — 2026-12-08
- Start procesu: usługę wyzwalającą wybiera się w oknie z szukaniem (zamiast chmurek zdarzeń).

## 0.38.0 — 2026-12-07
- Zadanie manualne: zamiast sekcji „Formularz obiektu” element „Obiekt” w formularzu (typ obiektu, warunki wskazujące rekordy instancji albo krok odczytu, poprawianie i zapis). Podgląd: „Tylko do odczytu” i zależne od niego „Można odrzucić” w jednym miejscu.

## 0.37.2 — 2026-12-07
- „Zwiń pozostałe poole” przeniesione z nagłówka poola na zewnątrz, w prawy górny narożnik: zakładka leży w całości poza obrysem poola (nie nakłada się na jego ramkę), wyrównana do wysokości nagłówka; po kliknięciu znika, gdy nie ma już innych rozwiniętych pooli.

## 0.37.1 — 2026-12-02
- Start „Zdarzenie”, parametr tabelowy: pole wiersza zdarzenia dla każdej kolumny (wpisane albo wybrane z drzewa pierwszego wiersza, także zagnieżdżone `ProductId.IBAN`), puste pole dopasowuje kolumnę po nazwie. Tabela kroku ze źródłem „Dane zdarzenia” przejmuje kolumny parametru po wskazaniu go.

## 0.37.0 — 2026-12-02
- Start „Zdarzenie”: źródło wartości parametru jako dwa wyraźnie rozdzielone tryby „Wpisz stałą wartość” / „Weź z pola zdarzenia” (wcześniej dwa odnośniki zlane pod polem). Tryb pola zdarzenia: pole ścieżki plus odnośnik „Wybierz pole zdarzenia” (z przykładu zdarzenia).

## 0.36.0 — 2026-12-01
- Bloczek startowy bez „Harmonogramu”. Przy starcie „Z rozmowy” odnośnik do nowej usługi wyzwalającej „Harmonogram” z tym procesem.

## 0.35.0 — 2026-12-01
- Start „Zdarzenie”: parametr z pola zdarzenia ma pod polem podpowiedzi ścieżek z przykładu zdarzenia (wartości proste, a do tabeli listy obiektów). Puste odwołanie jest oznaczone jako błąd pola.

## 0.34.0 — 2026-11-30
- Wartość pola: obok przycisku dwie ikony, „Ustaw stałą wartość” (pole do wpisania widoczne w sekcji) i „Wybierz z procesu” (otwiera wybór źródła). Wybór źródła nie ma już pola stałej wartości.
- Wybór źródła w dwóch kolumnach: najpierw sam schemat, po kliknięciu kroku obok kolumna z wartościami. Szerokość kolumn zmienia się przeciągnięciem uchwytu albo strzałkami.
- Schemat tylko do odczytu: bez ustawień agenta i bez podpowiedzi o przenoszeniu na „+”.

## 0.33.1 — 2026-11-28
- Wybór źródła „Dane startowe”: bez przebiegu drzewo danych zdarzenia z przykładowego żądania usługi, która publikuje zdarzenie startu.

## 0.33.0 — 2026-11-28
- Zwijanie poola na płótnie: przycisk w nagłówku zwija pool do wąskiego paska z nazwą (pionowo) i liczbą kroków, przewody do jego kroków wchodzą w pasek, wewnętrzne i punkty „+” w nim znikają (`computeLayout(spec, folded)`). „Zwiń pozostałe” zostawia jeden pool. Stan w przeglądarce (`useFoldedPools`, `abpm.process.folded.<id>`), nie w definicji.

## 0.32.0 — 2026-11-28
- „Publikuj wynik” (D1): karta „Nowy wynik czy aktualizacja”, domyślnie nowy wynik. Przełącznik „Aktualizuj istniejący rekord” odsłania obiekt, pole klucza (etykiety, klucz API w widoku zaawansowanym), wartość klucza, podpowiedź, po czym szukamy, i wybór „Gdy nie znajdziemy wyniku”: utwórz nowy albo zatrzymaj krok. Sekcja „Status” usunięta, status to pole formularza typu „Status”.

## 0.31.0 — 2026-11-28
- Wybór źródła pokazuje tylko kroki na drodze od startu (albo wejścia ścieżki błędu) do bloku (`reachable.ts`: `reachableBefore`, `pickSpec`), kroki za blokiem i inne gałęzie znikają ze schematu. Pola formularza kroku wybiera się w podglądzie formularza, krok zapisu do obiektu daje pola zapisanego rekordu (`field:krok.pole`).

## 0.30.2 — 2026-11-28
- Parametry wejściowe procesu edytuje kreator w trybie `params` (bez pól wyboru, układu i wyniku, bez dodawania sekcji).

## 0.30.1 — 2026-11-28
- Bloczki na płótnie i w palecie mają kolor rodzaju (agent, formularz, obiekt, publikacja, podproces, zdarzenie startowe, bramka, oczekiwanie, koniec) z tokenów `--kind-*` (`index.css`, Tailwind `kind-*`), kontrast ≥ 4.5:1 w obu motywach sprawdzany w `src/test/contrast.test.ts`.

## 0.30.0 — 2026-11-26
- „Jak znaleźć rekord”: przełącznik „Prosto” / „Zaawansowanie”. Tryb zaawansowany to lista reguł jak mały przepływ (karty połączone strzałką „Nie znaleziono”): warunek we wspólnym edytorze filtrów z wartościami z wyboru źródła, „Gdy znaleziono jeden”, „Gdy znaleziono kilka”, kolejność i usuwanie, na końcu „Gdy żadna reguła nie znajdzie rekordu”. Przełączenie zamienia pola dopasowania na reguły. Podsumowanie sekcji np. „3 reguły, na końcu dodaj nowy”.

## 0.29.0 — 2026-11-26
- Wybór źródła wartości ze schematu procesu (`SourcePicker`, podwidok „Proces > Krok > Pole > Źródło”): kanwa tylko do odczytu, klikalne tylko kroki poprzedzające edytowany krok na jakiejkolwiek ścieżce (`predecessors` w `muting.ts`, z pętlami i drogami błędu), reszta wygaszona, edytowany krok wyróżniony, start jako „Dane startowe procesu”. Pod schematem to, co daje krok: cały wynik (przy odczycie „Rekordy odczytane z obiektu”), pola formularza, dane agenta i odpowiedzi narzędzi z próbki jako drzewa do kliknięcia, dla startu parametry i dane zdarzenia. Stała wartość i, przy zapisie wierszy, kolumny tabeli do kliknięcia. Na telefonie lista kroków poprzedzających zamiast schematu.
- `SourceButton` pokazuje opis („Weryfikacja klienta > NIP”, „Start > Numer zamówienia”, „Stała: PL”), nigdy wyrażenia. Stare ręczne wyrażenia: najlepszy opis albo „Wartość z kroku X (ścieżka niestandardowa)”, wartość zostaje do czasu nowego wyboru. Usunięte pole „Wyrażenie źródła” i ręczne wpisywanie nazwy kolumny. Status w „Publikuj wynik” wybiera się tak samo (stała albo wartość z kroku).
- Nowy wybór we wszystkich miejscach: zapis i odczyt obiektu (także filtry), formularz obiektu w zadaniu, publikacja, parametry podprocesu, pola formularzy kroków (wstrzykiwany do kreatora formularza).

## 0.28.0 — 2026-11-26
- Nagłówek każdego kroku pokazuje ikonę i nazwę rodzaju („Zapis do obiektu”, „Podgląd”, „Odczyt z obiektu”…) nad nazwą kroku (`StepKindHeader`, także w krokach z formularzem).
- „Zapisz do obiektu” w zwijanych sekcjach z podsumowaniem (stan per rodzaj kroku): Obiekt (widoczna etykieta „Wybrany obiekt”), Co zrobić z rekordem, Jak znaleźć rekord (uporządkowana lista pól dopasowania z oknem wyboru, kolejnością i usuwaniem, opis pod ikoną informacji), Ile rekordów (jeden albo dla każdego wiersza, tabele jako „Tabela: krok: pole”, tylko pola typu tabela i odczyty z obiektu), Wartości pól (tylko uzupełnione, wymagane i pola dopasowania, reszta przez „Dodaj pole”, licznik „Uzupełnione 4 z 37 pól”). Zapis bez zmian formatu (`record_key` + `record_keys`).
- „Odczytaj z obiektu” (Obiekt, Filtry, Limit) i „Publikuj wynik” (Rekord, Status, Wyszukiwanie) w tych samych sekcjach, przypisy w ikonach informacji.

## 0.28.0 — 2026-11-26
- Bloczek „Uruchom proces” pokazuje awatar agenta, który zaczyna podproces (obok „Zaczyna: agent”).
- Oko przy rodzaju kroku w palecie (po najechaniu, gdy proces ma takie kroki): tylko kroki zaznaczonych rodzajów (kolejne kliknięcia dokładają rodzaje), reszta kroków i przewodów przygaszona. Stan widokowy w pamięci strony, „Pokaż wszystko” przy powiększeniu też go zdejmuje.
- Lista kroków zwiniętej grupy leży nad kolejnymi krokami (węzeł z otwartą listą idzie na wierzch).

## 0.27.0 — 2026-11-26
- Grupowanie jednakowych akcji (tylko widok, `grouping.ts`): łańcuch co najmniej 2 kroków zapisu, odczytu, publikacji albo uruchomienia procesu w jednym torze, połączonych jednym przejściem bez rozgałęzień, to jeden bloczek „Zapisz do obiektu ×3” z nazwami. Klik pokazuje listę kroków (nazwa otwiera krok), strzałki na bloczku rozwijają i zwijają grupę, stan per proces w przeglądarce (`abpm.groups.<id>`), od powiększenia 130% grupy rozwijają się same, ręczny wybór ma pierwszeństwo. Zadania agentów się nie grupują.

## 0.26.0 — 2026-11-26
- Zadanie manualne: karta „Formularz obiektu” (obiekt, rekordy z kroku odczytu albo jeden po kluczu, „Zapisz poprawki w obiekcie”).

## 0.25.0 — 2026-11-26
- Bloczek „Uruchom proces” pokazuje „Zaczyna: agent” (pierwszy osiągalny krok podprocesu z agentem, `subprocessStart.ts`, pamięć na czas edycji). Przy pierwszym wyborze podprocesu bloczek staje w torze agenta, który zaczyna podproces, jeśli proces ma taki tor. Można go przenieść między torem agenta a poolem systemowym, pusty pool systemowy znika.

## 0.24.0 — 2026-11-26
- Start „Inny proces” z podpowiedzią. Bloczek „Uruchom proces”: procesy pomocnicze na górze wyboru, polecenie dla AI, a w widoku zaawansowanym przy każdym parametrze (z opisem z podprocesu) źródło albo opis dla AI, ostrzeżenie o nieaktualnych parametrach.

## 0.23.0 — 2026-11-26
- „Odczytaj z obiektu”: filtr przez `FilterBuilder` (wartość ze źródła), zapis jako drzewo.

## 0.22.0 — 2026-11-26
- Wybór obiektu w krokach „Odczytaj z obiektu”, „Zapisz do obiektu” i „Publikuj wynik” przez `PickerChoiceField` (foldery obiektów, szukanie). Agent poola i proces w „Uruchom proces” przez `ChoiceField` (okno z szukaniem powyżej 5).

## 0.21.0 — 2026-11-26
- Właściwości procesu: pole „Obsługa błędów” (Domyślna systemowa z nazwą procesu z Ustawień, Inny proces z wyborem, Brak).

## 0.20.1 — 2026-11-26
- „Publikuj wynik”: pole „Wartości do wyszukiwania wyniku” (wcześniej „Dodatkowe numery do wyszukiwania”) z podpowiedzią.

## 0.20.0 — 2026-11-26
- Wygaszanie ścieżek: oko na przewodzie (na gałęziach bramki i przewodach błędu widoczne od razu, na pozostałych po kliknięciu w przewód) przygasza ścieżkę od niego do końca albo do scalenia z widoczną ścieżką. Pętla leżąca w całości na wygaszonej ścieżce gaśnie razem z nią (`muting.ts`, największy punkt stały wśród kroków osiągalnych od klikniętych przewodów). „Pokaż” na przewodzie wygaszonym pośrednio zdejmuje korzenie przed nim.
- Przy `+ − []`: „Przygaś ścieżki błędów” (przewody błędu i zwroty), a gdy coś jest wygaszone, pionowy suwak przygaszenia (0,05 do 0,6) i „Pokaż wszystko”. Osobnych przycisków `−`/`+` dla suwaka nie ma, suwak obsługuje strzałki.
- Stan wyłącznie widokowy, w pamięci przeglądarki (`abpm.muted.<processId>`, `abpm.canvas.dim`), nie trafia do definicji i nie tworzy wersji. Działa też w podglądzie wersji. Bez narzędzi Budowniczego XBPM (to widok, nie konfiguracja, jak Zatoka).
- Odstępy przewodów (`layout.ts`): porty rozstawione do 36 px, równoległe odcinki w szczelinie co 14 px (`laneStep`), wysokość szczeliny rośnie z liczbą odcinków (górne oszacowanie z grafu, `gapHeight`), kanały powrotów co 12 px, etykieta pętli na wysokości rzędu kroków zamiast w szczelinie. Proces liniowy zachowuje dotychczasowe odstępy.

## 0.19.0 — 2026-11-25
- Krok „Publikuj wynik” (formularz tylko do odczytu, powiązanie z rekordem, status stały albo ze źródła, numery do szukania). Upsert z dalszymi polami dopasowania (np. telefon, potem e-mail) i wyrażenie źródła w oknie wyboru (`input:`, `data:`, `tool:`).

## 0.18.0 — 2026-11-25
- Podgląd wersji (`/processes/:id/versions/:n`): kanwa tylko do odczytu (`readOnly`: bez palety, „+”, przeciągania, usuwania i łączenia), różnice względem szkicu, „Przywróć do szkicu” po potwierdzeniu; link „Podgląd” w historii.

## 0.17.0 — 2026-11-24
- Wersje procesu: pasek stanu, „Opublikuj” jako podwidok, „Odrzuć zmiany”, historia wersji z porównaniem i przywracaniem, znacznik wersji i szkicu na kafelku.

## 0.16.0 — 2026-11-24
- Kroki „Zapisz do obiektu” i „Odczytaj z obiektu”: paleta, ikony, ustawienia kroku (obiekt, tryb, mapowanie pól ze źródeł wybieranych z listy, filtry).

## 0.15.0 — 2026-11-24
- Krok „Zadanie manualne” i „Podgląd i akceptacja”: kliknięcie na kanwie otwiera od razu kreator formularza (adres kroku przekierowuje), a nazwa, polecenie, „Można odrzucić” i usuwanie kroku są w karcie nad formularzem. Bez pośredniego ekranu i przycisku „Edytuj formularz”.

## 0.14.0 — 2026-11-24
- Kreator widoku kroku „Podgląd i akceptacja”: przycisk „Zaproponuj widok z AI” (`POST /process-runs/suggest-form`) wstawia formularz do poprawienia.

## 0.13.0 — 2026-11-23
- Kreator formularza zadania manualnego dostaje źródła z poprzednich kroków (tabela z kroku, pole z zadania).

## 0.12.0 — 2026-11-23
- Kotwica i czerwony przerywany przewód „gdy błąd” na każdym kroku poza końcem.

## 0.11.0 — 2026-11-23
- Podgląd: przełącznik „Można odrzucić”, kotwica „gdy odrzucone”, bez pola „Polecenie dla człowieka” (wstęp = pole „Tekst informacyjny”); pole limitu czasu podprocesu; klucze palety.

## 0.10.0 — 2026-11-24
- Blok „Podgląd i akceptacja” (`review`): formularz tylko do odczytu / częściowo edytowalny z polami wiązanymi z poprzednimi krokami (+ AI).

## 0.9.0 — 2026-11-24
- Blok „Uruchom proces” (wybór procesu, dane wejściowe, limit czasu); przycisk „Uruchom” na kafelku procesu.

## 0.8.3 — 2026-11-23
- Akcja Duplikuj przeniesiona z edytora procesu na kafelek listy procesów; kopia pojawia się na liście bez opuszczania widoku.

## 0.8.2 — 2026-11-23
- Panel bloczków szerszy (treść „Zadanie manualne” się mieści) i zwijany do samych ikon; stan zapamiętany w przeglądarce.

## 0.8.1 — 2026-11-23
- Zmiana toru jednym przeciągnięciem: krok (poza oczekiwaniem i zadaniem manualnym) można upuścić na punkcie „Przenieś do: <agent>” w innym poolu, na wysokości kroku — kolejność i przejścia zostają (`moveToPool`, punkty `lane:<krok>:<pool>` w `computeLayout`, widoczne tylko podczas przeciągania).
- Podczas przeciągania znikają niedostępne punkty „+” (m.in. „Krok już tu jest”) — zostają tylko cele, na które można upuścić.

## 0.8.0 — 2026-11-23
- Bloczek „Zadanie manualne” (`manual`): w poolu systemowym razem z oczekiwaniami (`SYSTEM_KINDS`), polecenie dla człowieka + formularz budowany w podwidoku `/processes/:id/steps/:stepId/form` (`StepFormBuilderPage`, kreator z modułu `forms`). „Uruchom” w nagłówku edytora gotowego procesu (`/runs/new?process=`).

## 0.7.0 — 2026-11-23
- Strzałki przeciągane z kotwic kroków (albo klik kotwicy i klik kroku): „dalej”, powrót do wcześniejszego kroku, gałąź bramki, „gdy odrzucone” z zadania z akceptacją. Klik w strzałkę pokazuje kosz (Delete też usuwa). Żadnego wskazywania kolejnych kroków w ustawieniach.
- Bez bloczka „Przegląd”; strzałki zadania z akceptacją podpisane „po akceptacji” / „gdy odrzucone”. Oczekiwanie: w ustawieniach tylko czas i liczba ponowień.

## 0.6.0 — 2026-11-23
- Bloczek „Oczekiwanie”: zawsze w poolu „System” (tworzy się i znika sam, bez ustawień); czas z gotowymi wzorami, „Idź dalej” albo „Ponów krok” (który, ile razy) — na kanwie przerywany przewód „ponów”.
- Pool jako ścieżka błędu (przełącznik w ustawieniach poola; czerwona ramka i znacznik na kanwie).
- Zadanie: zamiast „Co ma zrobić agent” opcjonalny „Dodatkowy focus w tym procesie”; obok podsumowanie agenta tylko do odczytu (`AgentSummary`).

## 0.5.0 — 2026-11-23
- Bez bloczków „Pytanie” i „Akceptacja” oraz poola człowieka: w ustawieniach zadania przełączniki „Agent może dopytać człowieka” i „Człowiek akceptuje wynik”; na karcie zadania znaczki. Pool = zawsze agent (formularz bez rodzaju).

## 0.4.0 — 2026-11-23
- Bloczek startowy na kanwie (nad pierwszym krokiem, zielony przewód): co uruchamia proces — człowiek z czatu, zdarzenie albo harmonogram cron (gotowe wzory); klik otwiera podwidok startu. Zamiast przełącznika „Proces zaczyna się tutaj” i plakietki START na kroku.
- Szczegóły kroku tylko z treścią: bez rodzaju, poola i „następnie/do poprawki”; bramka — warunki gałęzi z kanwy (kropka w kolorze gałęzi). Polecenie kroku w edytorze WYSIWYG (sekcje, punkty, podpunkty).
- Nazwa i opis procesu w podwidoku pod ikoną ołówka (bez pól nad kanwą).
- Usunięty pierwszy krok oddaje start jedynemu następnikowi (nie końcowi).
- Bramkę można przeciągnąć na „+” (np. pod niższy krok) — przenosi się razem z gałęziami, zmienia się tylko wejście (`moveGate`).
- Usuwanie kroku prosto z kanwy: kosz na karcie (po najechaniu) albo klawisz Delete; krok odłącza się bez rwania procesu, „Cofnij” przez 8 s.

## 0.3.0 — 2026-11-23
- Naprawa: karty kroków klikalne w przeglądarce (React Flow nadaje `pointer-events: none` węzłom niezaznaczalnym — karta włącza zdarzenia sama).
- Przeciąganie wskaźnikiem (adaptacja xbpm `pointerDnd`/`DragLayer`) z palety i **istniejących kroków**: duch z opisem miejsca i poola, pulsujące dozwolone „+”, przyciąganie do najbliższego „+” (56 px), plakietka „Wstaw tutaj” / „Niedostępne”, wyszarzone źródło, Escape anuluje, auto-przesuwanie przy krawędzi, komunikaty `role=status`.
- Przeniesienie kroku (`moveStep`/`detachStep`): proces się nie rwie (wejścia prowadzą do następnika), id i treść zostają; bramki nie przenosi się.
- Animacje: kroki, poole, przewody (`d`), etykiety i „+” płynnie przejeżdżają po każdej zmianie; uniesienie karty przy najechaniu; `prefers-reduced-motion` wyłącza.
- Znaczek uwag na dole kanwy (nie zasłania nagłówków poolów).

## 0.2.0 — 2026-11-23
- Kanwa jak w xbpm: React Flow (kółko przesuwa, Ctrl+kółko powiększa, „Dopasuj”, minimapa), autolayout z grafu (adaptacja xbpm `canvas/layout.ts`: rangi, tory rozgałęzień, trasy ortogonalne, pętle po marginesie poola).
- Poole jako pasy w kolorze awatara agenta; kroki jako karty z paskiem rodzaju, plakietką START i liczbą uwag; gałęzie bramki w kolorach z warunkiem na etykiecie, zwroty do poprawki przerywane.
- Nowe kroki: paleta rodzajów (przeciągnij na „+” albo kliknij — na końcu) i menu „+” na przejściach, pod krokami, nad startem i w pustym poolu (rodzaje wg poola). Wstawienie na przejściu wchodzi pomiędzy, przegląd wraca do poprzednika.
- Uwagi jako zwijany znaczek na kanwie; edytor na pełną szerokość. Usunięte: ręczne wiersze, przeciąganie kroków między wierszami, podwidok „nowy krok”.

## 0.1.0 — 2026-11-23
- Lista procesów (kafelki: awatary torów, liczba kroków, gotowy / do uzupełnienia), nowy proces jako podwidok.
- Edytor: poole jako pionowe tory, kroki jako kafelki w wierszach, strzałki przejść (przerywane — do poprawki, etykieta — warunek bramki); przeciąganie kroku między wierszami i torami; nazwa i opis w miejscu; uwagi z linkami do kroku/poola.
- Podwidoki poola (agent z listy albo człowiek) i kroku (rodzaj zgodny z torem, instrukcje, „po kroku”, następnie / po akceptacji / do poprawki, gałęzie bramki, start; limit poprawek w widoku zaawansowanym).

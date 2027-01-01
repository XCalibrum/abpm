# CHANGELOG — F07 runs

## 0.47.0 (2027-01-01)
- „Wykorzystanie AI”: kafelki i wykres w systemowym stylu graficznym stron.

## 0.47.0 (2026-12-31)
- „Przebieg w czasie”: na szerszym ekranie schemat po lewej, a szczegóły kroku, droga i podsumowanie po prawej. Po przewodzie schematu biegnie smuga wskazująca wybraną chwilę. Klik w bloczek wybiera go w drodze przebiegu, kolejne kliki przechodzą po rundach. „Dane wejściowe” to zwijana sekcja, bez osobnego „Pokaż” w środku.

## 0.46.0 (2026-12-31)
- Wiersz skutku pokazuje środowisko usługi.

## 0.45.0 (2026-12-31)
- Rozwinięte filtry w uruchomieniach, aktywności, zużyciu i kolejce zadań zostają po powrocie na ekran.

## 0.44.0 (2026-12-30)
- Zadania oceny i zapoznania się mają czat z agentem.

## 0.43.1 (2026-12-30)
- Dziennik: rodzaj wpisu dodatku bez własnego tekstu pokazuje nazwę dodatku.

## 0.43.0 (2026-12-29)
- Przebiegi, Zadania, Wyniki, Dziennik, Zużycie i procesy obce: każda lista zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.42.1 (2026-12-29)
- Ekran zadania z własnym asystentem chowa ośmiornicę ekranu.

## 0.42.0 (2026-12-29)
- „Przebieg w czasie”: zamiast torów osi czasu cienki suwak, a czasy kroków, przerwy między nimi i modele AI pul są na schemacie.

## 0.41.1 (2026-12-29)
- Aktywność AI: wywołania agenta od stylów stron w grupie asystenta.

## 0.41.0 (2026-12-28)
- Sekcja „Wiedza” przy zakończonym przebiegu: przeczytane dokumenty i powiązania.

## 0.40.0 (2026-12-28)
- Dziennik i zużycie: praca agenta powiązań wiedzy (filtr i etykiety).

## 0.39.2 — 2026-12-27
- Kroki puli systemowej mają na osi czasu osobny tor „System”.

## 0.39.1 — 2026-12-27
- Kroki na osi czasu mają kolory i ikony takie jak na schemacie.
- Ramka wybranego kroku przy krawędzi toru nie jest ucięta.

## 0.39.0 — 2026-12-27
- Oś czasu przebiegu: wyższe tory w żywych barwach gałęzi (te same co przewody na schemacie), bez kreskowania. Odrzucone, błąd i czekanie mają własny kolor i ikonę.
- Wrócił przycisk odtwarzania (także spacja na osi): przesuwa chwilę od początku albo od wybranego miejsca, a schemat idzie za nią.

## 0.38.2 — 2026-12-27
- „Prowadź mnie przez ten proces” tylko przy zadaniu manualnym w pętli.

## 0.38.1 — 2026-12-27
- Zadanie z danymi obiektu pokazuje „Pokazano N z M rekordów”, gdy nie ma w nim wszystkich.

## 0.38.0 — 2026-12-27
- Raport „Obce wartości”: wywołania czekające na decyzję (Zezwól, Odmów) i oznaczenie werdyktu bariery.
- Przebieg: linie punktów kontrolnych pokazują stan (czeka na gałęzie, sprawdza, czeka na decyzję, sprawdzone, poprawione, odrzucone, błąd).
- Zadanie z punktu kontrolnego: poprawki „było, będzie” do przyjęcia wszystkich albo wybranych, dalej bez zmian, odrzucenie procesu z potwierdzeniem.

## 0.37.0 — 2026-12-27
- Uruchamianie procesu: wybór w oknie z szukaniem i stronami, serwer oddaje tylko procesy gotowe do startu (liczy się opublikowana wersja, więc szkic z uwagami nie chowa procesu).
- Filtr procesu na liście przebiegów to okno z szukaniem i stronami.

## 0.36.0 — 2026-12-27
- Widok przebiegu: zamiast odtwarzacza (odtwórz, stop, prędkość, suwak) oś czasu jako sterownik. Każda równoległa gałąź ma swój tor, paski pokazują, co i jak długo trwało, a długie czekanie jest skrócone i podpisane prawdziwym czasem.
- Kliknięcie, przeciągnięcie (także palcem) i strzałki ustawiają chwilę. Schemat pokazuje stan w tej chwili, również kilka kroków naraz, i sam podjeżdża do tych spoza widoku.
- Trwający przebieg dopisuje się na żywo. Długie przebiegi mają miniaturę całości i okno wokół wybranej chwili, a droga przebiegu jest podzielona na strony.
- Przy trwającym przebiegu dociągane są tylko zmiany osi czasu.

## 0.35.0 — 2026-12-26
- Zadania: strony, szukanie i filtr procesu po stronie serwera (kolejka po 10, pozycja liczona z całej listy, adres `?task=` otwiera właściwą stronę).
- Sprawy napraw mają strony.

## 0.34.0 — 2026-12-26
- Usunięte oznaczenia „Wynik z dowodem” w przebiegu.

## 0.33.0 — 2026-12-26
- Ośmiornica w prawym dolnym rogu zadania manualnego otwiera czat z agentem, jak w edytorze procesu.
- Praca agenta przy zadaniu jest widoczna: plakietka z ośmiornicą i klepsydrą.
- Skutki czekające w poczekalni na karcie przebiegu: odliczanie, „Zatrzymaj”, rozstrzygnięcie wyniku niepewnego. Karta „Poczekalnia” na liście przebiegów obejmuje też skutki z rozmów. Stany „Czeka w poczekalni” i „Rozstrzygnij wynik”.
- Ikony w nagłówku zadania: agent do pomocy (z wyborem), „Biorę to”, prowadzenie przez proces i przejście do przebiegu.

## 0.32.0 — 2026-12-26
- Karta „Obce wartości, które sterują narzędziem” w przebiegu i raport `/runs/foreign` (przycisk „Obce dane” na liście przebiegów).
- Własne widoki w menu przy filtrach (Przebiegi i Wyniki), wybór kolumn w tabeli wyników.
- „Biorę to” przy zadaniu (oddanie, przejęcie po potwierdzeniu, kto i od kiedy, także w kolejce), lista odświeża się zdarzeniami. Zadanie zamknięte przez kogoś innego zostaje na ekranie z wpisanym tekstem.

## 0.31.0 — 2026-12-25
- Zadania: karta „Jedna decyzja dla wielu spraw” i podgląd grupy (`/tasks/together/:groupKey`) z częścią wspólną, różnicami, zaznaczaniem i jedną decyzją (A39 `attention`).
- Karta „Co ten przebieg zrobił na zewnątrz” (`RunEffects`) w szczegółach przebiegu.

## 0.30.0 — 2026-12-24
- Wyniki zadań: foldery własne i procesów, zmiana nazwy, przeciąganie i przycisk „Przenieś”.

## Niewydane
- Gałęzie mają zwijane kroki i dane wejścia i wyjścia, oś czasu ma równoległe pasy, a start procesu pozwala wskazać krok, przed którym przebieg się zatrzyma.
- Bramka równoległa w przebiegu: lista gałęzi ze stanem, kroki gałęzi na osi czasu i na schemacie, stany „Zatrzymany”, „Czeka na blokadę” i liczba cofniętych zapisów, „Wznów od kroku” i „Zatrzymaj przed krokiem” w oknie z szukaniem, „Idź dalej” z punktu zatrzymania.
- Start procesu pokazuje od razu to, co wynika z bloczka startowego: „Z rozmowy” czat z agentem, „Z formularza” i „Z obiektu” same parametry. Bez pól „Podsumowanie” i „Dane wejściowe”. Proces ze zdarzenia nie ma startu ręcznego.

## 0.28.0 — 2026-12-21
- Zadanie do odhaczenia (`kind: ack`): treść i przycisk „Zrobione”. `HumanTask.notify`.

## 0.27.0 — 2026-12-14
- Zadanie manualne: mały pasek „Szablon” (wypełnij z szablonu z cofnięciem, zapisz dane jako szablon).

## 0.28.0 — 2026-12-14
- Zadania do zrobienia: otwarte jest jedno zadanie, reszta czeka w kolejce nad nim (poprzednie i następne, liczniki po procesach, rozwijana lista, szukanie, od najstarszych albo najnowszych). Wpisany tekst nie ginie przy przeskakiwaniu. Link z przebiegu otwiera właściwe zadanie.

## 0.26.1 — 2026-12-14
- Ośmiornica zapisu wie, co zrobiła: „Przeczytano" przy oznaczaniu wyniku i „Zapisano szkic" przy szkicu zadania zamiast ogólnego „Zapisane!".

## 0.26.0 — 2026-12-14
- Asystent zadania manualnego: wysuwany czat, propozycje zmian z akceptacją, zapis szkicu formularza.

## 0.25.1 — 2026-12-14
- Dziennik na żywo: zadania w toku i w kolejce mają w historii nazwę stanu i ikonę, zamiast klucza tłumaczenia.

## 0.25.0 — 2026-12-08
- Start procesu: dołączanie rekordów i rekord wybrany z góry.

## 0.24.0 — 2026-12-07
- Dziennik na żywo (`/log`): historia stronicowana po 50 (Poprzednie/Następne, zakres „1–50 z N”, „Strona 1 z 2”) zamiast przycisku „Więcej”. Zmiana filtra wraca na pierwszą stronę.

## 0.23.0 — 2026-12-07
- Rekordy elementu „Obiekt” w miejscu elementu w formularzu, w układzie obiektu, także tylko do wglądu.

## 0.22.0 — 2026-12-02
- Dziennik na żywo (`/log`) zastępuje Kolejkę zadań i Historię napraw w menu: widok Lista (Teraz i Historia wszystkich zadań AI z filtrami rodzaju, wyniku i wykonawcy) oraz Zatoka. Widok Morze usunięty. Dawne `/queue`, `/live`, `/repairs` przekierowują.
- Lista przebiegów: plakietki statusu, filtry procesu i okresu pod „Więcej filtrów”. Historia napraw jest w przebiegu (karta), a błędy startu bez przebiegu pod listą.

## 0.21.1 — 2026-12-02
- Dane wejściowe przebiegu: tabele jako tabele, JSON zdarzenia sformatowany w bloku, bez numerowanej listy i surowego `abpm-table`.

## 0.21.0 — 2026-12-02
- Widok przebiegu: oczekujące zadanie to link do ekranu Zadania (bez formularza w przebiegu). Sekcje Wynik, Na żywo, Odtwarzacz i Metryki zwijane.
- Odtwarzacz pokazuje proces tylko do odczytu z podświetloną drogą (przebyte kroki i przewody, reszta wygaszona, bieżący krok z ramką). Lista kroków zwijana. Brakujący czas trwania nie jest pokazywany.

## 0.20.1 — 2026-12-02
- Kolejka zadań: sekcja „Zakończone” (wynik i czas), listy z przewijaniem.

## 0.20.0 — 2026-12-02
- Zadania asystenta napraw w skrzynce: „Wznów proces” (wartości od AI z pewnością, źródłem i ostrzeżeniami, pola do uzupełnienia, odrzucenie przebiegu albo zdarzenia) i „Popraw proces” (było i będzie, tryby wykonaj, kontynuuj, zastosuj). Znacznik „Czeka na decyzję” przy przebiegu.

## 0.19.0 — 2026-12-01
- Lista przebiegów stronicowana po 50 (Poprzednie i Następne, zakres „1–50 z N”, „Strona 1 z 2”) zamiast „Pokaż kolejne”. Odświeżanie trzyma bieżącą stronę.
- Filtr procesu z adresu `/runs?process=<id>` jako znacznik „Proces: nazwa” z przyciskiem zdjęcia filtra.
- Przy przebiegu krótki dopisek źródła startu: zdarzenie z nazwą, harmonogram, podproces, po błędzie, formularz zewnętrzny.

## 0.18.0 — 2026-11-26
- Zadanie z formularzem obiektu: jeden rekord jako formularz rekordu, wiele jako lista z edycją w wierszu i znacznikiem „poprawiony”, wysyłane są tylko zmienione pola.

## 0.17.1 — 2026-11-26
- Ręczny start nie pokazuje procesów pomocniczych (start „Inny proces”).

## 0.17.0 — 2026-11-26
- Kolejka zadań ma trzy widoki: Lista, Morze i Zatoka (`LiveBoard` z modułu `live`). Wybór w adresie (`?view=`), zapamiętany między wejściami. W Zatoce kolejka nie jest odpytywana. Pozycja „Zatoka” zniknęła z menu, `/live` przekierowuje do `/queue?view=live`.

## 0.16.0 — 2026-11-25
- Wyniki zadań: filtry procesu i statusu, rekord biznesowy w kafelku, filtr `?subject=` z linków. Licznik nowych wyników przy „Zadania” w menu.

## 0.15.0 - 2026-11-25
- Dziennik pracy agenta pokazuje zdarzenia `delegation` jako zwijane karty (agent, zadanie, status, koszt, wynik).

## 0.14.0 - 2026-11-25
- Kolejka zadań: przełącznik Lista/Morze (pamiętany w przeglądarce). „Morze” (`SeaScene`, Canvas 2D): ośmiornica na agenta, statki w kolejce FIFO, kolory i podpisy agentów (ośmiornica i statek), statek walczy z ośmiornicą do końca zadania, udane zadanie kończy się zatopieniem statku, nieudane jego ucieczką i krakenem (katastrofa tylko po błędzie, bez przycisku), sztorm z piorunami przy przeciążeniu kolejki. Tłok: do 240 ośmiornic (siatka, rozmiar i szczegóły zależne od liczby, przy ponad 40 agentach tylko pracujący, statek w mackach nad głową zamiast długich macek), do 5 rzędów statków w kolejce z licznikiem reszty, huragan z ulewą, wiatrem i seriami piorunów. `/runs/queue` (limit 500) zwraca `agent_color` i `finished` (wyniki z ostatniej minuty). Respektuje `prefers-reduced-motion`.

## 0.13.0 - 2026-11-25
- Ekran „Kolejka zadań” (`/queue`, `QueuePage`): miejsca w puli, trwające i czekające zadania, odświeżanie co 3 s.

## 0.12.0 — 2026-11-25
- Usunięto stronę `PublicFormPage` (`/public/processes/:slug`).

## 0.11.1 — 2026-11-24
- Szczegóły przebiegu linkują do wersji procesu, na której działał; start oferuje tylko opublikowane procesy.

## 0.11.0 — 2026-11-24
- Odtwarzacz przebiegu w szczegółach: droga kroków z rundami i przewodami „gdy odrzucone”/„gdy błąd”, odtwarzanie z prędkością 0,5x/1x/2x, krok wstecz i dalej, suwak osi czasu, klawiatura (spacja, strzałki), panel kroku i podsumowanie. Bez animacji przy `prefers-reduced-motion`.

## 0.10.1 — 2026-11-24
- Uruchomienie z konkretnego procesu (`/runs/new?process=`): ekran pokazuje tylko ten proces (tytuł „Uruchom: nazwa” i opis), bez listy pozostałych. Lista wyboru zostaje tylko przy uruchomieniu bez wskazanego procesu.

## 0.10.0 — 2026-11-24
- Wyniki zadań: zakładki „Do zrobienia” i „Wyniki zadań” na ekranie Zadania (`/tasks/results`), lista kafelków z szukaniem i filtrem Nowe, szczegóły z formularzem tylko do odczytu (prawdziwa tabela) i panelem „Skąd te dane” (oś kroków i źródło każdego pola).

## 0.9.0 — 2026-11-23
- Zadanie manualne z prefillem i tabelą (wybór wierszy).

## 0.8.0 — 2026-11-23
- Podgląd: „Akceptuję”/„Odrzucam” z powodem i wartościami pól edytowalnych, wariant z jednym przyciskiem „Dalej”.

## 0.7.0 — 2026-11-24
- Publiczny formularz `/public/processes/:slug` (poza menu, do osadzenia w iframe; numer zgłoszenia, klucz idempotencji); źródło startu w szczegółach przebiegu; start z rozmowy zapisuje źródło „chat”.

## 0.6.0 — 2026-11-24
- „Dane wykonania” (sumy przebiegu i metryki kroków) tylko w widoku zaawansowanym; brak pomiaru jako „—”.

## 0.5.0 — 2026-11-24
- Usuwanie przebiegu (szczegóły) i zbiorcze zaznaczanie na liście; znacznik liczby otwartych zadań przy „Zadania” (shell).

## 0.4.0 — 2026-11-24
- Start procesu: pole „Podsumowanie” (puste → AI streszcza dane wejściowe); „Dodatkowy prompt” i „Dane wejściowe” w edytorze WYSIWYG.
- Strona przebiegu: podsumowanie, „Wznów” dla przerwanego przebiegu, log pracy agenta na żywo (myślenie, narzędzia) — włączany w Ustawieniach.

## 0.3.0 — 2026-11-23
- „Kontynuuj” na zakończonym przebiegu: start procesu (`/runs/new?from_run=`) z wiedzą z przebiegu (wejście, wyniki kroków, wynik, błąd) jako wejściem i dodatkowym promptem.

## 0.2.0 — 2026-11-23
- Lista przebiegów zamiast kafelków: wiersze, filtr statusu, szukanie po nazwie, „Pokaż kolejne” (API ze stronicowaniem).

## 0.1.0 — 2026-11-23
- Pierwsza wersja: lista i szczegóły przebiegu, skrzynka zadań, start procesu (też z czatu).

- Lista przebiegów bez przycisku „Uruchom proces”, szukanie w danych i wynikach. Szczegóły przebiegu pokazują tylko odtwarzacz (bez drugiej listy kroków).

## 0.29.0 — 2026-12-21
- Ekran „Wykorzystanie AI” (`/usage`, tylko administrator, menu Monitoring): kafelki (koszt z CLI, tokeny, wywołania, średni i najdłuższy czas) za wybrany okres, wykres w czasie (koszt, tokeny albo wywołania), zakładki Procesy, Agenci, Użytkownicy, Modele, Źródła i Wywołania z sortowaniem i stronami, zwijane filtry (proces, agent, użytkownik w oknach wyboru, model, źródło), klik w grupę pokazuje jej wywołania, wywołanie prowadzi do przebiegu procesu albo rozmowy.

# Changelog: pages (F12)

## 0.38.0 (2027-01-02)
- Styl stron w trybie fotorealistycznym dodaje zdjęcie na górze strony, osobne dla każdego stylu, a styl „Zwykły” bierze je z wybranego motywu.

## 0.37.0 (2027-01-01)
- Pięć stylów graficznych stron (wykresy, karty, tabele, liczby; kolory z definicji wykresu). W elemencie „Style” można wyłączyć styl systemowy i wybrać własny strony.

## 0.36.0 (2027-01-01)
- Przejście na kolejną stronę listy, wybór w filtrze i zmiana zakresu pokazują loader nad przygaszonymi dotychczasowymi danymi (tabela, liczby, wykresy, galeria, tablica, kalendarz, oś czasu).
- Wybór obiektu w ustawieniach komponentu oznacza obiekty zewnętrzne.

## 0.35.0 (2027-01-01)
- „Strony” pokazują te same foldery co „Edycja stron”, tylko do oglądania i bez pustych. Otwarta strona ma folder w ścieżce powrotu.
- Obie listy pokazują wszystkie strony, także ponad 100.

## 0.34.1 (2027-01-01)
- Wykresy: stała wielkość liter na każdej szerokości, etykiety osi nie nachodzą na siebie.

## 0.34.0 (2026-12-31)
- Szukanie komponentu w palecie i w oknie dodawania (bez względu na polskie znaki).
- Wysokość palety dopasowuje się do wolnego miejsca, więc sama nie dokłada paska przewijania całej strony.
- Koniec podstron: znika menu podstron, ścieżka powrotu i przejmowanie stylu.

## 0.33.1 (2026-12-31)
- Ustawienia klocków wizytówki i sekcji mają widoczne podpisy przy przyciskach wyboru (np. „Kafli w rzędzie”).
- W klocku „Kafle” podgląd stoi z prawej obok listy kafli, w układzie jak na szerokim ekranie.

## 0.33.0 (2026-12-31)
- Edytor strony ma zwijane sekcje „Podstawowe informacje” i „Układ strony”.
- Paleta komponentów stoi z prawej i zostaje na ekranie przy przewijaniu. Gdy czat z agentem albo przewodnik zwężają edytor, wraca nad płótno.
- Komponenty w palecie i w oknie dodawania są podzielone na zwijane grupy: Układ, Dane, Widoki, Działania, Treść, Strona WWW.
- Z edytora znika wybór strony nadrzędnej i „Pokazuj w menu”. Zapisane wcześniej powiązania działają i nie giną przy zapisie.

## 0.32.0 (2026-12-31)
- Klocki dodatków w palecie (np. „Rozmowa z agentem” z Talkera), wybór elementu w oknie z szukaniem, rysuje je `web/public.js` dodatku.

## 0.31.0 (2026-12-31)
- Właściwości każdego komponentu i sekcji otwierają się jako podwidok z breadcrumbem, tak jak formularz, style i klocki wizytówki. Okna właściwości już nie ma.

## 0.30.0 (2026-12-30)
- Edytor strony ma tę samą ośmiornicę co inne ekrany, także przy nowej stronie.

## 0.29.2 (2026-12-30)
- Strona bez elementów mówi o tym zamiast pustego ekranu.

## 0.29.1 (2026-12-30)
- Podgląd dla gości bez kart: elementy jeden pod drugim, po prawej klamra z oczkiem i opisem.

## 0.29.0 (2026-12-30)
- Usługa „Strona”: zamiast listy przełączników jest „Podgląd dla gości”, czyli strona tylko do odczytu z oczkiem przy każdym elemencie. To, co gość zobaczy i zrobi, stoi przy elemencie.

## 0.28.0 (2026-12-30)
- Link „Zalogowani w XBPM” prowadzi na stronę w XBPM (uprawnienia strony), publiczne API nie wydaje mu danych. Usługa chowa wtedy wybór dla gości, ramkę i paczkę. Wybór elementów zostaje tylko dla stron z tabletami. Przełącznik dostępu ma podpis „Dostęp”.

## 0.27.1 (2026-12-30)
- Stronę usługi „Strona” widać jak „Proces do uruchomienia” w formularzu: pole z nazwą i ikona otwierająca stronę.
- „Pobierz paczkę” działa od pierwszego zapisu usługi. To, czego paczce jeszcze brakuje, jest ostrzeżeniem, nie blokadą.

## 0.27.0 (2026-12-30)
- Usługa „Strona” ma ikonę oraz sekcje „Podstawowe informacje” i „Konfiguracja”. Zamiast przełącznika „Strona dostępna pod linkiem publicznym” jest „Włączona” w pierwszym wierszu.

## 0.26.1 (2026-12-29)
- Lista stron i urządzeń zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.26.0 (2026-12-29)

- Ekran linku publicznego przeniesiony do usługi wyzwalającej „Strona”. W edytorze jest tylko odnośnik „Link i urządzenia”.
- Adresy ramki: dodawane po jednym w oknie, usuwane pojedynczo. Paczka bez wyboru adresu.
- „Uprawnienia” z edytora i z kafelka listy, użytkowników wybiera się w oknie z szukaniem i stronami.

## 0.25.0 (2026-12-29)
- Klocki strony WWW w palecie (menu, baner, kafle, pytania, stopka), ustawienia bez kodu: pozycje i punkty dodawane po jednej, przeciągane i usuwane, wybór celu linku, tło i szerokość sekcji.
- Strona z menu, banerem albo stopką wyświetla się jak zwykła strona WWW (bez ramki XBPM, pełna szerokość, menu zwijane na telefonie).
- Podgląd w edytorze: komputer i telefon. Podgląd klocka obok jego ustawień.

## 0.24.0 (2026-12-29)
- Link publiczny: karta „Paczka na własny serwer” (ZIP składany w przeglądarce z `/page-package/`, adres XBPM albo mostu w `config.js`, instrukcja PL/EN).
- Osobny build `vite.package.config.ts` (wejście `pagePackage.tsx`, adresy względne, linki po `#`).

## 0.23.0 (2026-12-29)
- Urządzenia strony: lista ze stronami i szukaniem, dodawanie, jednorazowy kod z linkiem i kodem QR, zmiana nazwy i czasów, odwołanie, ikona aplikacji, instrukcja przypięcia iPada i Androida w (i).
- Kiosk `/kiosk/<slug>/`: instalowalna aplikacja jednej strony (pełny ekran), bez menu i wyjścia z aplikacji, powrót na start po bezczynności, odświeżanie danych, komunikat o braku sieci i samoczynny powrót (także przy starcie, `kiosk-sw.js`).
- Formularz i oś czasu: spóźniona odpowiedź nie nadpisuje nowszej, oś czasu odświeża się po zapisie na stronie.

## 0.22.1 (2026-12-29)
- Link publiczny: teksty, grafiki i przyciski są częścią zgody, nowe lub zmienione są oznaczone do ponownego zapisania.

## 0.22.0 (2026-12-29)
- Link publiczny strony (podwidok z edytora i z udostępniania): włączanie z potwierdzeniem, wybór elementów, podstron i działań gości, opis słowami co gość zobaczy i zrobi, zmiana linku, adresy stron dla ramki i kod do skopiowania.
- Strona gościa `/public/page/<token>` bez menu aplikacji, na własnym API publicznym. Filtr z wieloma wartościami ma okno z szukaniem.

## 0.21.0 (2026-12-29)
- Przycisk „Pomocnik” w edytorze strony: rozmowa obok płótna, niezapisane zmiany i nowa strona są najpierw zapisywane jako szkic, w czasie pracy agenta edytor jest zablokowany, potem płótno się odświeża, a „Cofnij” przywraca stronę sprzed prośby.

## 0.20.0 (2026-12-29)
- Element „Style” (tylko w edytorze): wygląd opisany słowami, agent układa style, podgląd w jasnym i ciemnym motywie, poprawki i cofanie, dziedziczenie po stronie nadrzędnej. Kod stylów w widoku zaawansowanym.
- Gotowa strona: stabilne klasy `xp-*` i atrybuty `data-*`, style zamknięte w kontenerze strony.

## 0.19.0 (2026-12-29)
- Nowe komponenty: „Galeria” (siatka, rzędy kategorii, slajdy ze zdjęć i filmów), „Wolne terminy” (tydzień i dzień, wybór terminu albo zakresu) i „Kanban” (przeciąganie, na dotyk przycisk „Przenieś”).
- Formularz: pola wypełniane automatycznie (z linku, kalendarza albo filtra), po rezerwacji kalendarz się odświeża.

## 0.18.0 (2026-12-29)
- Przycisk na stronie (otwórz stronę, adres, uruchom proces z formularzem startu), kliknięcie wiersza i boxa otwiera podstronę z rekordem.
- Strona nadrzędna, menu podstron, ścieżka powrotu. Filtry strony zostają w adresie. Układ rekordu: nazwane układy opisane jako widok wymuszony.

## 0.17.0 (2026-12-29)
- Formularz na stronie ustawia się na podwidoku w kreatorze (przeciąganie, kolumny, ukrywanie, własne etykiety i podpowiedzi, start z układu obiektu albo szablonu), zamiast „Wybierz pola”.
- Pole „Odwołanie”: okno z szukaniem i stronami. Teksty formularza w innych językach.
- Formularz w trybie nowego rekordu nie pokazuje filtrów.
- Opis automatycznego układu rekordu mówi o warunkach układów (wskazany układ jest pokazywany zawsze).

## 0.16.0 — 2026-12-26
- Edytor strony: wybór przy konflikcie zapisu, znacznik „X edytuje” i odświeżanie.

## 0.15.0 — 2026-12-21
- Komponent „Chat z agentem”: agent z okna wyboru, powitanie, wysokość, wcześniejsze rozmowy oglądającego. Rozmowa przez API strony (`EmbeddedChat` z modułu chat), bez prawa uruchamiania agentów.
- Komponent „Formularz”: nowy rekord albo zmiana rekordu wybranego w oknie z szukaniem lub wskazanego filtrem strony, pola z układu albo wybrane, napis na przycisku i komunikat po zapisie, błędy przy polach.
- Rekord, Formularz i szczegóły osi czasu wskazują nazwany układ rekordu (`LayoutField`).

## 0.13.0 — 2026-12-21
- Komponent „Zegar”: cyfrowy, analogowy i tekstowy, strefa czasowa, 12 albo 24 godziny, sekundy i data.
- Wykresy: kolumny, obszar i pierścień, serie (obok siebie, w stosie, procentowo), paleta, legenda, wartości na wykresie, siatka, tytuły osi, linia celu, format liczb, kolejność, top N z grupą „Inne”, suma narastająca, grupowanie dat po dniu, tygodniu, miesiącu, kwartale i roku.

## 0.12.0 — 2026-12-15
- Komponent „Grafika”: wybór zdjęcia, kadr i szerokość w ustawieniach, render bez ramki karty gdy nie ma tytułu.

## 0.11.0 — 2026-11-30
- Lista w „Pracy” nie pokazuje stron bez komponentów. W Konfiguracji strona zostaje, bo tam ją uzupełniasz albo usuwasz.

## 0.10.0 — 2026-11-30
- Okno właściwości komponentu: typ widać w nagłówku (ikona i nazwa typu), także gdy komponent ma własną nazwę.

## 0.9.0 — 2026-11-30
- Liczba kolumn sekcji przyciskami - i + w nagłówku sekcji na kanwie, bez strzałek lewo/prawo na komponentach (jest przeciąganie).
- Rekord: na stronie i od razu na kanwie edytora w sekcjach i kolumnach obiektu, przypis bez „karta klienta 360”.

## 0.8.0 — 2026-11-26
- Filtr komponentu przez `FilterBuilder` (okno z grupami I/LUB i nawiasami, wartość stała albo parametr filtra strony), zapis jako drzewo.

## 0.7.0 — 2026-11-25
- Działania wiersza powiązanego rekordu: Wyniki, Przebieg i Ponów (po potwierdzeniu, przechodzi do nowego przebiegu).

## 0.6.0 — 2026-11-25
- Wiersz powiązanego obiektu z `result_field` ma link „Wyniki” do wyników zadań tego rekordu.

## 0.5.0 — 2026-11-24
- Edytor strony: stan szkicu, Opublikuj, Odrzuć zmiany, historia z przywracaniem; edytor czyta szkic, widok stron opublikowaną wersję; znacznik wersji na kafelku.

## 0.9.0 — 2026-11-24
- Builder: przenoszenie całych sekcji przeciąganiem (też na koniec strony), duplikowanie komponentu, strzałki do sąsiedniej kolumny, cofnij i ponów (przyciski oraz Ctrl+Z, Ctrl+Y; zmiany w oknie właściwości to jeden krok).

## 0.8.0 — 2026-11-24
- Sekcja jako box z kolumnami: każda kolumna to stos komponentów z własnym polem do upuszczania (także pusta), przeciąganie z palety i między kolumnami, kolejność w stosie, „Dodaj sekcję” na dole. Podgląd zachowuje puste kolumny.

## 0.7.0 — 2026-11-24
- Filtr strony pokazuje etykiety opcji wyboru.

## 0.6.0 — 2026-11-24
- Pole „Dodaj komponent” na końcu każdej sekcji (upuszczenie z palety, przeniesienie karty albo wybór z listy), także dla pustej sekcji.

## 0.5.0 — 2026-11-24
- Sekcje z 1 do 4 kolumn w builderze i podglądzie (siatka 12-kolumnowa), strona na całą szerokość ekranu (`Page wide`), bez wyboru Cała/Połowa.

## 0.4.0 — 2026-11-24
- Podgląd strony w „Pracy” bez żadnej edycji i udostępniania (te akcje tylko w Konfiguracji).

## 0.3.0 — 2026-11-24
- Builder stron jak w Lightning App Builder: paleta komponentów (przeciągnij albo kliknij), kanwa w układzie strony, właściwości komponentu w oknie, kolejność i szerokość na kanwie.

## 0.2.0 — 2026-11-24
- Szablon Customer 360, Importuj i Eksport strony.

## 0.1.0
- Podgląd stron w „Pracy” (filtr strony, karta wartości, wykresy, tabela, Customer 360, Markdown), edytor i udostępnianie w Konfiguracji → Edycja stron.

- Przypis z rodzajem komponentu na kafelku, filtry w osobnej sekcji z grupami LUB, bez szablonu Customer 360.

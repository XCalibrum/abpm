# CHANGELOG — F08 forms

## Niewydane
- `FormBuilder editOnly`: sam edytor, bez przełącznika na podgląd.
- `LayoutMode.settings`: ustawienia pola w układzie. `FormFill custom`: własne kontrolki pól.
- `FormBuilder layout`: tryb układu rekordu (paleta z gotowymi polami obiektu, bez tworzenia i edycji pól).
- Pole „Plik” w parametrach procesu. Wybór obiektu i rekordu w oknie z szukaniem (rekordy stronami). `FileFieldInput` i `FileValue` przeniesione z `objects`.

## 0.31.0 — 2026-12-21
- Parametry procesu typu „Użytkownik” (`user`) i „Grupa użytkowników” (`group`): w palecie tylko przy parametrach wejściowych, w `FormFill` wybór w oknie z szukaniem i stronami (`PrincipalInput`), wartość to identyfikator.

## 0.30.0 — 2026-12-15
- Element „Grafika” (`image`) w palecie kreatora (też w szablonach, wyzwalaczu Formularz i polach obiektu jako grafika sekcji), render w `FormFill` z kadrem i szerokością.

## 0.29.0 — 2026-12-14
- `FormBuilder`: `record.related` (element palety „Lista powiązana” i bloczki pod sekcjami).

## 0.28.0 — 2026-12-14
- Opis dla AI „jak ma wyglądać” tylko przy wyborze, tabeli i tekście informacyjnym. Proste pola bez niego.
- Kreator bez bloku podglądu: treść tekstu informacyjnego wpisuje się wprost, bez widoku „Zaawansowany”.

## 0.27.0 — 2026-12-14
- `FormBuilder` z `allowed`: paleta tylko ze wskazanymi rodzajami pól.

## 0.26.0 — 2026-12-08
- Pola wielowierszowe w edytorze WYSIWYG także przy wypełnianiu formularza (`FormFill` bez właściwości `rich`).

## 0.25.0 — 2026-12-08
- Parametr „Rekord obiektu”: istniejący albo nowy rekord z formularzem obiektu (`ObjectForm.tsx`, `objectFormModel.ts`).

## 0.24.0 — 2026-12-08
- Parametr „Rekord obiektu” i wybór rekordu (`RecordPicker.tsx`), „Dodaj rekord”.

## 0.23.0 — 2026-12-08
- `FormBuilder` w trybie pól obiektu (`record`, typ `RecordMode`): paleta z polami „Odwołanie” i „Plik”, własne ustawienia i podgląd.

## 0.22.0 — 2026-12-07
- Element „Obiekt” w palecie (grupa Dane), ustawienia i podgląd dostarcza edytor kroku (`object`, `renderObject`). Przełącznik „Tylko do odczytu” przeniesiony z płótna do ustawień kroku.

## 0.21.0 — 2026-12-07
- Paleta pola: ikona (i) (`InfoTip`) z opisem przy czterech polach grupy „Wynik” (status, kwota, dane, JSON) — tylko w palecie, nie na formularzu. Opisy w i18n (`form.type_hint.*`, PL + EN).

## 0.20.0 — 2026-12-01
- Miejsca upuszczenia widoczne od początku przeciągania (lekki kolor akcentu), pod kursorem mocniej podświetlone.
- Sekcja jako element palety w grupie „Układ”: klik dodaje ją za zaznaczoną sekcją, przeciągnięcie wstawia w wybrane miejsce. Sekcje przestawia się przeciąganiem za uchwyt w nagłówku. Bez przycisku „Dodaj sekcję” pod formularzem.

## 0.19.1 — 2026-11-28
- `PathTree`: odnośnik `{"$file": …}` to zmienna plikowa (liść „plik: nazwa (typ)”).

## 0.19.0 — 2026-11-28
- `FormPickPreview`: podgląd formularza do wskazania pola (układ sekcji i kolumn, najechanie podświetla, klik wybiera).
- Widok „Źródła” w kreatorze formularza kroku: podgląd na całą szerokość z opisem źródła każdego pola, klik w pole dzieli widok 3/5 i 2/5 z wyborem źródła tego pola (przełączanie pól bez zamykania, na wąskim ekranie panel pod formularzem).

## 0.18.0 — 2026-11-28
- Przełącznik „Techniczny” z nagłówka kreatora zastąpiony przełącznikiem „Zaawansowany” w oknie pola (stan zapamiętany w przeglądarce, dawne ustawienie przenoszone, domyślnie wyłączony). Nagłówek okna pola pokazuje ikonę i nazwę rodzaju, np. „Wybór jednej opcji”. Kolumny tabeli widać zawsze.
- Opcje wyboru w widoku zwykłym: lista z dodawaniem, usuwaniem i kolejnością przeciąganiem, klucz ze sluga etykiety (unikalny w polu) idzie za etykietą do zapisu, potem zostaje stały. W widoku zaawansowanym klucz edytowalny z kontrolą unikalności i ostrzeżeniem, gdy zapisana opcja znika albo dostaje nowy klucz. Bez komunikatu „Najpierw dodaj opcje wyboru.”.
- Opis dla AI „jak ma wyglądać” i źródło „Stała wartość” wykluczają się (`hideConst`, asystent AI ukryty przy stałej wartości).
- `FormBuilder mode="params"`: paleta tylko z polami danych (Podstawowe, Dane), bez dodawania sekcji.

## 0.17.1 — 2026-11-28
- Wybór źródła „Z kroku procesu” i „Dane zdarzenia” otwiera się tylko po kliknięciu przycisku (zmiana zakładki kliknięciem albo strzałkami już go nie otwiera). Zakładka „Dane przebiegu” nazywa się „Informacje o przebiegu”. Usunięty tekst pustego formularza („Dodaj pierwsze pole...”), pusty formularz to samo pole upuszczania.

## 0.17.0 — 2026-11-26
- Źródła „Z kroku procesu” i „Dane zdarzenia” w polu formularza wybiera się w podwidoku schematu procesu (`FieldSourcePicker` wstrzykiwany przez edytor procesu), zapis `step`/`part`/`field`/`path`/`operation` bez zmian. Usunięte pola „Ścieżka w danych”, okna wyboru kroku i pola oraz wybór części wyniku. `PathTree` i `useStepSamples` udostępnione innym modułom.

## 0.16.0 — 2026-11-26
- Formularz tylko do odczytu: w wyborze źródła nie ma „Wpisze człowiek”, nowe pole dostaje źródło „Z kroku procesu”, a pole wpisywane przez człowieka (stary zapis albo włączenie trybu) pokazuje „Pole w formularzu tylko do odczytu musi mieć źródło danych.” i blokuje zapis (`problems`, kod `no_source`).

## 0.15.0 — 2026-11-25
- Pola wyniku tylko do odczytu: status (etykieta i kolor z opcji), wartość z walutą, dane (pary), dane surowe (zwijany JSON z kopiowaniem). Źródła „Dane zdarzenia”, „Dane agenta” i „Odpowiedź narzędzia” ze ścieżką i drzewem pól z próbki (ostatni przebieg albo przykład MOCK).

## 0.14.0 — 2026-11-24
- Przełącznik „Techniczny” w nagłówku kreatora: wyłączony = opis słowami i propozycja AI z zatwierdzeniem „Zastosuj”, włączony = ustawienia ręczne.

## 0.13.0 — 2026-11-24
- Wspólny `FieldSourceEditor`: zakładki Wpisze człowiek, Z kroku procesu, Stała wartość, Dane przebiegu, AI wybierze (wieloliniowa wskazówka do 1000 znaków). Krok i pole z zadania wybiera się w oknie z wyszukiwarką i stronicowaniem (po 50), więc 1000 kroków nie jest rysowane naraz. „Pole z zadania” oferuje tylko kroki z polami. Nazwy części: „Cały wynik kroku (tekst)”, „Link z kroku”, „Plik z kroku”, każda z jednozdaniową podpowiedzią.
- Opcje wyboru `{key, label}` z kluczem generowanym od razu z etykiety (widocznym obok, stałym po zapisie). Stała wartość wyboru wybiera się z listy opcji.
- Ustawienia per rodzaj: liczba (najmniej, najwięcej, krok, jednostka), data (data, data i godzina, godzina oraz zakres), tekst (największa długość, wzorzec). Pole do wypełnienia używa tych ustawień (atrybuty `min`, `max`, `step`, `maxlength`, właściwy typ pola daty).
- Tekst informacyjny: edytor WYSIWYG (`RichTextField`) dla treści statycznej albo „Wymaganie dla AI” (treść generuje AI przy zadaniu).

## 0.12.0 — 2026-11-24
- Element pola na kanwie ma ikony: kłódka (tylko do odczytu na poziomie pola, `editable=false`, widoczna w blokach podglądu), ołówek (ustawienia w oknie zamiast rozwijania pod polem), duplikuj (kopia z nowym kluczem zaraz po oryginale) i kosz. Przycisk duplikowania ze szczegółów usunięty. Dodanie pola nie otwiera okna. Błędy walidacji (np. brak opcji) widać też pod elementem.
- Tabela: format, wyrównanie i szerokość kolumny jako przyciski samych ikon (`aria-label` i `title`), blok podglądu tabeli usunięty.

## 0.11.0 — 2026-11-24
- Stała tabela: wiersze wpisuje się jako krotki (edytor wierszy: kolumny, dodaj i usuń wiersz) zamiast jednej wartości. Nowa kolumna dostaje stały klucz od razu.

## 0.10.0 — 2026-11-24
- Pole „Tabela”: nowy wygląd wyniku (`TableView`: nagłówek na szarym tle, paski, formaty wartości: liczba, data, link, plakietka, wyrównanie i szerokość kolumn). Ustawienia w czterech podpisanych blokach: podgląd na żywo, kolumny (nazwa, format, wyrównanie, szerokość, kolejność góra/dół, duży przycisk dodawania), wygląd (nagłówek, paski, zagęszczenie), wybór wierszy.

## 0.9.0 — 2026-11-24
- Kreator: ustawienia zaznaczonego pola rozwijają się pod nim na całą szerokość sekcji (koniec z wąską trzecią kolumną), ponowny klik je zwija. Tryb „Tylko do odczytu” (przełącznik nad sekcjami) ustawia wszystkim polom `editable=false` i `required=false` i ukrywa opcje „człowiek może zmienić wartość” i „wymagane”.

## 0.8.0 — 2026-11-24
- `FormFill`: pole tekstowe tylko do odczytu renderuje Markdown.

## 0.7.0 — 2026-11-23
- Pole „Tabela” (kreator: kolumny, tryb wyboru, źródła; `FormFill`: wiersze jako radio/checkbox, bez poziomego przewijania), `withPrefill`, `toPayload`.

## 0.6.0 — 2026-11-23
- Źródło pola „Dane przebiegu” (komunikat i krok błędu, nazwa procesu, link, czas startu).

## 0.5.0 — 2026-11-23
- Pola „Pusta linia” (`spacer`) i „Tekst informacyjny” (`info`, Markdown): paleta w grupie „Układ”, `FormFill` rysuje pustą komórkę siatki / tekst bez pola wejściowego, `inputCount`, `isInput`; `initialValues` pomija je.

## 0.4.0 — 2026-11-24
- Nazwa sekcji edytowana w miejscu; układ sekcji (1/2 kolumny); potwierdzenie usunięcia tylko sekcji z polami; tryb tylko do odczytu (`FormFill readOnly`, „—” przy braku danych); wiązania pól z krokami procesu wybierane z list (`FormBuilder review`).

## 0.1.0 — 2026-11-23
- Pierwsza wersja: kreator formularza (paleta, płótno, panel, podgląd) i `FormFill`.

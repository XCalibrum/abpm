# CHANGELOG — F02 settings

## 0.40.0 (2027-01-02)
- Przełącznik „Fotorealistyczne” dla motywu, stylu stron i stylu schematu procesu, zdjęcia są dla wszystkich motywów, stylów stron i stylów schematu.

## 0.39.0 (2027-01-02)
- Przełącznik „Fotorealistyczne” przy motywie (na razie Pingwiny): zdjęcia pisklęcia, tła i ryby zamiast rysunków.

## 0.38.0 (2027-01-01)
- Karty „Pomoc AI w zapytaniach” i „Polecenia listy tabel” przeniesione do ustawień dodatku, który daje systemy.

## 0.37.0 (2027-01-01)
- Karta „Polecenia listy tabel” pod „Pomocą AI w zapytaniach”: administrator zmienia polecenia, którymi operacja „Lista tabel i kolumn” czyta system, i przywraca domyślne.

## 0.36.0 (2027-01-01)
- Ustawienie „Styl graficzny stron”. Dotychczasowy „Styl graficzny” nazywa się „Motyw i maskotki”.
- Karta „Wygląd” w dwóch kolumnach: po prawej przykład z walką agenta, logowaniem w wybranym motywie i wykresem w stylu stron.
- Karta „Schemat procesu” w dwóch kolumnach: po prawej przykładowy proces w wybranym stylu i kierunku.

## 0.35.0 (2027-01-01)
- Karta „Pomoc AI w zapytaniach”: osobna instrukcja dla każdego systemu, z przywracaniem domyślnej.

## 0.34.0 (2027-01-01)
- Karta „Baza danych aplikacji” (System, tylko administrator): obecna baza, skrypt SQL i podwidok zmiany bazy ze sprawdzeniem, przeniesieniem danych i postępem.

## 0.33.0 (2026-12-31)
- Komendy lokalne: argumenty, parametry i zmienne środowiska jako listy z oknem dodawania i edycji. Parametr ma gotowe rodzaje wartości (liczba, identyfikator, z listy), zmiana jego nazwy poprawia argumenty.

## 0.32.0 (2026-12-31)
- „Procesy / Przebiegi”: karta „Agenci” zwijana, opis stylu grafik pod (i), a bariera na obcych danych, limity biblioteki plików i domyślny proces obsługi błędów w jednej karcie „Konfiguracja”.

## 0.31.1 (2026-12-31)
- „Wygląd” i „Płótno”: etykiety nad polami zamiast po przeciwnej stronie ekranu.

## 0.31.0 (2026-12-31)
- Komendy lokalne: lista bez linii poleceń, sekcje komendy zwijane, „Włączona” w pierwszym wierszu, „Wybierz” przy polu Program (okno z dyskiem serwera).

## 0.30.0 (2026-12-30)
- Poczta ma podmenu „Skrzynka i wygląd” oraz „Szablony”. Szablony to lista (Użytkownicy, Goście), każdy z podwidokiem tekstu i podglądu.

## 0.29.0 (2026-12-30)
- Czwarty styl graficzny „Pingwiny (Antarktyda)”.

## 0.28.1 (2026-12-29)
- Wygląd wiadomości: podgląd i próba nie pokazują już „Zapisane”, a „Przywróć tekst gotowy” usuwa z pól także odrzucony szkic.

## 0.28.0 — 2026-12-29
- Zakładka Poczta: karty „Wygląd wiadomości”, „Szablony” i „Podgląd” (jasny, ciemny, telefon, wysłanie próby).

## 0.27.0 (2026-12-29)
- „Modele AI”: sekcja „Pomocnik stron” (wykonawca, model, wysiłek).

## 0.26.0 (2026-12-29)
- „Modele AI”: sekcja „Agent od stylów” (wykonawca, model, wysiłek).

## 0.25.0 (2026-12-29)
- Karta „Schemat procesu”: obok stylu wybór układu, pionowego albo poziomego.

## 0.24.0 (2026-12-29)
- „Procesy / Przebiegi”: karta „Styl schematu procesu”, wspólna dla wszystkich użytkowników.

## 0.23.0 (2026-12-28)
- „Procesy / Przebiegi”: karta „Agent powiązań wiedzy” (włącznik, wykonawca i model, limity, historia zadań).

## 0.22.0 (2026-12-28)
- Zakładka „Optymalizacja”: Doktor procesów, kompilator, praca równoległa (przeniesiona z Claude CLI), asystent napraw z jego agentem i Bliźniak (przeniesione z „Procesy / Przebiegi” albo nowe).

## 0.21.0 — 2026-12-28
- Karta „API danych” (Ustawienia, System): klienci API, wybór obiektów w oknie, sekret, OpenAPI.

## 0.20.0 — 2026-12-27
- Zakładka Claude CLI: przełącznik „Praca równoległa” (`runtime.fork_enabled`, domyślnie wyłączony).

## 0.19.0 — 2026-12-27
- Zakładka procesów: karta bariery na argumentach sterujących (wyłączona, ostrzeżenie, blokada).

## 0.18.0 — 2026-12-27
- Domyślny proces obsługi błędów i agent napraw wybierane w oknie z szukaniem i stronami.

## 0.17.0 — 2026-12-26
- Poczta: czas czekania wiadomości agentów w poczekalni.

## 0.16.0 — 2026-12-24
- XBPM Voice i Gotowe paczki przeniesione do zakładki Dodatki.
- Karta XBPM Voice w zakładce System.

## Niewydane
- Ustawienia, System: karta „Gotowe paczki i integracje” (`PacksCard`): przełącznik pobierania katalogu z portalu, stan połączenia, data ostatniego pobrania, odświeżenie i wejście do paczek z portalu (dla uprawnienia do serwerów MCP).
- Języki, Teksty aplikacji: teksty pogrupowane według miejsca w aplikacji (Agenci, Procesy, Ustawienia i inne, `textAreas.ts`) z nagłówkami i filtrem „Miejsce w aplikacji”. Klucze tekstów nie są już pokazywane.
- Ustawienia, System: Modele AI, Wyzwalacze z internetu, Aplikacje zewnętrzne, Komendy lokalne, Dziennik aplikacji i Dane z XBPM widać tylko w widoku zaawansowanym. „O programie” weszło do karty „System” (wersja i stan bazy w niej w widoku zaawansowanym).
- Ustawienia, System: karta „Aplikacje zewnętrzne” — włączenie API dla aplikacji, trzy kanały integracji (pulpit, poczta, Salesforce) jako przełączniki z jednym zdaniem o tym, co dają, oraz adresy: strona zgody, powroty Outlook, Gmail, Salesforce, CORS, most. Wyłączony kanał chowa wybór w edytorze procesu („Dostępny w aplikacjach”) i wycina procesy tego kanału z API aplikacji. (Osobna zakładka „Integracje” z commitu `1dad7c8`/`092c7d8` została scalona z tą kartą.)
- Styl graficzny (morski albo neuronowy) przeniesiony do Ustawień, System; dotyczy logowania, Zatoki i sceny w czacie (`shared/look.ts`).
- Zakładka „CLI” z podzakładkami Claude, Copilot i Cursor (stare adresy `?tab=claude|copilot` działają dalej), nowa podzakładka Cursor CLI.
- Ustawienia, System: karta „Aplikacje zewnętrzne” (włączenie API, adres strony zgody, adresy powrotu Outlook, Gmail, Salesforce, CORS, most).
- Ustawienia, System: karta „Komendy lokalne” i podwidok edycji z próbnym uruchomieniem (tylko `command.manage`, czyli administrator).

## 0.15.0 (2026-12-14)
- „Styl grafik i wykresów” w edytorze WYSIWYG.

## 0.14.0 (2026-12-08)
- Poczta: skrzynka loguje się Poświadczeniem wybranym w oknie z szukaniem zamiast własnego loginu i hasła.

## 0.13.0 (2026-12-08)
- Zakładka „Poczta” (`user.manage`): konto SMTP, wiadomość testowa, adres aplikacji w linkach i reset hasła z ekranu logowania.
- Logowanie: przy włączonej domenie można przejść na drugi rodzaj, uzupełnić pola i dopiero wtedy przełączyć (wcześniej przełącznik odmawiał, a pól nie było widać).

## 0.12.0 — 2026-12-08
- Modele AI: wysiłek także dla API zgodnego z OpenAI a w zakładce API zgodnego z OpenAI pole rozmiaru kontekstu.

## 0.11.0 (2026-12-08)
- Zakładka „Logowanie” (`user.manage`): konfiguracja logowania domenowego i test połączenia.

## 0.10.0 — 2026-12-08
- Karta „O programie” w zakładce System: wersja, właściciel praw, warunki licencji i link do portalu, gdy jest ustawiony (`GET /api/about`).

## 0.9.0 — 2026-12-01
- Nowy układ zakładek: Ogólne (Modele AI), wykonawcy, „Procesy / Przebiegi” (Agenci, domyślny proces obsługi błędów) i „System” (Wygląd, Dane z XBPM, w widoku zaawansowanym wersja i baza). Zakładka System widoczna zawsze.
- API zgodne z OpenAI: poświadczenie wybiera się w oknie z szukaniem (`CredentialPicker`) zamiast listy w miejscu.

## 0.8.0 — 2026-12-01
- Karta „Modele AI” w Ogólnych zamiast wyboru wykonawcy w karcie Agenci i kart `AiAgentCard`: trzy sekcje (Nowi agenci, Asystent AI, AI poola systemowego), w każdej wykonawca, model i znacznik z faktycznie używanym wykonawcą i modelem. Zmiana wykonawcy czyści model.

## 0.7.0 — 2026-12-01
- Karta „AI poola systemowego” w Ogólnych: wybór agenta, którego model prowadzi pracę AI poola systemowego w procesach. Wspólny komponent `AiAgentCard` z kartą Asystenta AI.

## 0.6.0 — 2026-11-30
- Karta „Asystent AI” w Ogólnych: wybór agenta dla asystenta pól tekstowych i podpowiedzi AI.

## 0.5.0 — 2026-11-28
- Karta „Dane z XBPM”: model osadzeń, stan indeksu (rekordy, w indeksie, z wektorem, ostatnia zmiana, błąd serwera) i „Przebuduj indeks”.

## 0.4.0 — 2026-11-26
- Zakładka „API zgodne z OpenAI”: karta „OpenHands (wykonawca działań)” ze stanem OpenHands (wersja albo polecenie instalacji, „Sprawdź”), w widoku zaawansowanym ścieżka do Pythona z OpenHands i limit kroków agenta. Nowa uwaga: serwer modelu podaje adres, działania wykonuje OpenHands.

## 0.3.0 — 2026-11-23
- Karta „Domyślny proces obsługi błędów” w Ogólnych.

## 0.2.0 — 2026-11-24
- Jedna kolumna z podmenu (zakładki): Ogólne (wygląd, domyślny wykonawca nowych agentów, limity), Claude CLI, GitHub Copilot CLI, API OpenAI, System (zaawansowane); zakładka w adresie `?tab=`.
- Każdy wykonawca: stan/połączenie i model domyślny wybierany z listy (`ModelField`); API OpenAI — adres, poświadczenie, lista modeli pobierana z dostawcy; ostrzeżenia o utraconych narzędziach.

## 0.1.0 — 2026-11-22
- Ustawienia: wygląd (motyw, widok zaawansowany), domyślny model, limity (zaawansowane), stan Claude CLI.

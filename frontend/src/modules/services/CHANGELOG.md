# CHANGELOG — services

## 0.33.0 (2027-01-01)
- Usługi wyzwalające: rodzaj „Rekord zewnętrzny” z obiektem, odstępem i stanem odpytywania, bez usuwania.

## 0.32.0 (2027-01-01)
- `ConnectorSettings`: pomoc AI i polecenia listy tabel systemów jednego dodatku. Odnośniki z edytora zapytań i „Co robi ta operacja” prowadzą do zakładki Dodatki.

## 0.31.0 (2027-01-01)
- „Co robi ta operacja” przy liście tabel mówi, że polecenia są wspólne dla systemu, i prowadzi administratora do Ustawień.

## 0.30.0 (2027-01-01)
- „Interfejs obiektu zewnętrznego” przy operacjach usługi: przypisanie metod, strony, pola wyszukiwania i próba listy.

## 0.29.0 (2027-01-01)
- „Pomoc AI” przy edytorze zapytania: pisze i poprawia zapytanie w języku systemu, także w źródle obiektu zewnętrznego.
- Kafelek i filtr usług pokazują system, np. PostgreSQL albo Redis.
- Operacja mówi, co robi, i pokazuje polecenia, które idą do systemu. „Wypróbuj” jest w samej operacji.
- „Argumenty sterujące” to teraz „Ochrona przed obcymi danymi” z wyjaśnieniem i skutkiem obecnego ustawienia.

## 0.28.0 (2027-01-01)
- Usługa systemu z dodatku, np. bazy danych (`/config/services/new-system`): pola połączenia osobno dla każdego środowiska, poświadczenie tylko pasującego rodzaju.
- Edytor zapytania: kolory, podpowiedzi, wybór tabeli, sprawdzanie w locie, formatowanie, parametry z treści i próba z wynikiem w tabeli. Treść dowolnego zapytania zapisuje się jako operację.
- Poświadczenie „Login i klucz prywatny”.

## 0.27.0 (2026-12-31)
- Serwer MCP: argumenty i zmienne środowiskowe jako listy z oknem. Jedną zmienną da się zmienić albo dodać bez wpisywania pozostałych.

## 0.26.0 (2026-12-31)
- Poświadczenia i MCP: „Podstawowe informacje” i „Konfiguracja” to osobne karty, bez wspólnej nadrzędnej.

## 0.25.0 (2026-12-31)
- Edycja operacji REST: „Operacja włączona” na górze, zwijane sekcje „Podstawowe informacje”, „Konfiguracja” (nagłówki, parametry wejściowe, schemat treści żądania), „Odpowiedzi” i przykłady MOCK.

## 0.24.0 (2026-12-31)
- MCP ma dwie zakładki: serwery i Narzędzia XBPM. Narzędzia to kafelki z szukaniem i filtrami oraz podgląd tylko do odczytu (nazwa, konfiguracja usługi, narzędzia, użycie, informacje).

## 0.23.0 (2026-12-31)
- Sprawdzenie połączenia przy każdym środowisku i wybór środowiska w „Wypróbuj”.

## 0.22.0 (2026-12-31)
- Przy kilku aktywnych środowiskach narzędzia usługi są osobno dla domyślnego i dla każdego z nich. Wybór w skillach i w zakresie kroku je rozróżnia.

## 0.21.0 (2026-12-31)
- Każde środowisko ma znacznik „Aktywne” (bez adresu wyłączony). Przełącznik u góry wybiera środowisko domyślne.

## 0.20.0 (2026-12-31)
- Cztery środowiska usługi: Testowe, Integracyjne, Preprodukcyjne, Produkcyjne.

## 0.19.0 (2026-12-31)
- Stałe nagłówki żądań w usłudze i w operacji (lista z dodawaniem i usuwaniem, podpowiedzi popularnych nazw). Metody HEAD i OPTIONS. Przełączniki w formularzu operacji mają widoczne podpisy.

## 0.18.4 (2026-12-31)
- Szczegóły usługi w dwóch sekcjach: „Podstawowe informacje” (nazwa, ikona) i „Konfiguracja”. Przełącznik środowiska ma etykietę „Środowisko”, a „Dane z zewnątrz” są w widoku zaawansowanym.

## 0.18.3 (2026-12-31)
- Formularz poświadczenia w dwóch zwijanych sekcjach: „Podstawowe informacje” (nazwa, ikona) i „Konfiguracja” (rodzaj, pola, logowanie). „Używane przez” jest osobną kartą pod formularzem, jak „Informacje”.

## 0.18.2 (2026-12-30)
- Katalog MCP: poprawiony układ listy kafelków (bez `li` w `li`).

## 0.18.1 (2026-12-29)
- Katalog MCP i portal zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.18.0 — 2026-12-29

- `CredentialPicker`: kilka rodzajów naraz i poświadczenie nieobowiązkowe. Usługi wyzwalające (Temat, Kolejka, webhook) wybierają poświadczenie w oknie z szukaniem.

## 0.17.0 — 2026-12-27
- Formularz operacji: wybór argumentów sterujących.

## 0.16.0 — 2026-12-26
- „Poczekalnia” (`HoldField`) w formularzu operacji nieodwracalnej, REST i publikacji do brokera.

## 0.15.0 — 2026-12-25
- „Ważność odczytu” w formularzu operacji tylko odczytu, z licznikiem odczytów obsłużonych wcześniejszym wynikiem.
- Przełącznik „Dane z zewnątrz” w karcie połączenia usługi.

## 0.14.0 — 2026-12-25
- Wybór „Czy skutek da się cofnąć” w formularzu operacji REST i publikacji do brokera.

## Niewydane
- Poświadczenie „Podpis SigV4”: klucze, region, nazwa usługi, kodowanie ścieżki (widok zaawansowany).
- Paczki z portalu: „Pobierz” przechodzi do podglądu importu (polecenia stdio do zatwierdzenia, braki poświadczeń) dla każdego rodzaju paczki.
- Katalog paczek: sekcja „Paczki agentów” z przyciskiem „Utwórz agenta” (włączony po instalacji serwerów MCP paczki).
- Paczki z portalu (`/config/mcp/portal`): wyszukiwanie, alfabet, strony, oznaczenie wersji niewspieranej, „Pobierz” dla paczek MCP (zapis przez import, dalej szczegóły paczki), ręczne odświeżenie, podpowiedź przy wyłączonym pobieraniu. Link z katalogu paczek.
- Formularz nowego serwera MCP: przycisk „Wybierz z gotowych” otwiera katalog paczek.
- Katalog paczek MCP (`/config/mcp/catalog`): wyszukiwanie, alfabet, filtry gotowości, poświadczenia i dostawcy, strony z serwera, kafelki albo tabela (wybór zapamiętany), podwidok szczegółów i instalacji paczki z przewodnikiem, zatwierdzeniem polecenia stdio i odinstalowaniem.
- Poświadczenie z logowaniem w przeglądarce: przycisk „Odłącz konto”, kafelek i filtr „Wymaga autoryzacji” obejmują też odłączone.

## 0.13.0 — 2026-12-15
- Lista poświadczeń: filtr „Pokaz tylko wymagające autoryzacji” (przełącznik w panelu filtrów) — zostawia kafelki bez zapisanego sekretu.

## 0.12.0 — 2026-12-14
- Poświadczenie „Logowanie w przeglądarce”: adres systemu, przejście do dostawcy, powrót z zapisanym połączeniem, „Zaloguj ponownie”.

## 0.11.0 — 2026-12-14
- Poświadczenie OAuth2 (server to server): wybór, czy sekret klienta idzie w treści żądania czy w nagłówku Basic.

## 0.10.0 — 2026-12-14
- Ekran usługi: zwijane sekcje (połączenie, każde środowisko, bezpieczeństwo, operacje), stan pamiętany.
- „Narzędzia XBPM” w MCP: opisy i nazwy narzędzi zawijają się zamiast urywać.

## 0.9.0 — 2026-12-01
- Usługa tematu albo kolejki: przycisk „Dodaj publikację” zamiast „Dodaj operację REST” (ekran usługi, lista usług bez narzędzi).
- Ekran usługi tematu albo kolejki: pole „Nazwa tematu” albo „Nazwa kolejki” zmienia operację publikacji (bez operacji zakłada `publikuj`). Formularz publikacji do kolejki: „Nazwa kolejki”, exchange w widoku zaawansowanym.
- Formularz usługi brokera: rodzaj „Temat” albo „Kolejka” (bez nazw Kafka i RabbitMQ), pole nazwy tematu albo kolejki. Po zapisie ekran usługi z gotowym narzędziem „Wyślij do…”. Znacznik operacji TEMAT albo KOLEJKA.
- Kreator: wybór „Kolejka lub temat” prowadzi do formularza usługi brokera (`/config/services/new-broker`): rodzaj (Kafka albo RabbitMQ), serwery albo adres AMQP, TLS z CA, poświadczenie, mechanizm SASL. Po zapisie od razu nowa publikacja.
- Operacja publikacji: temat albo exchange i routing key, pole klucza, przykład wiadomości (z niego schemat argumentu `body`), w widoku zaawansowanym schemat i stałe nagłówki.
- Ekran usługi brokera: znacznik KAFKA albo AMQP i miejsce docelowe przy operacji, karta „Bezpieczeństwo połączenia”, etykiety adresu środowisk.

## 0.8.0 — 2026-11-28
- Kreator operacji: pole „Etykieta” obok „Nazwa API”, nagłówek parametru pokazuje etykietę.

## 0.7.0 — 2026-11-26
- Przykład MOCK wybiera się na widoku operacji („Przykład zwracany przy włączonym MOCK”, zapis w `settings.mock_active` usługi). Karta usługi nie ma już listy „Aktywny przykład”, przy operacji w wykazie widać tylko `MOCK: nazwa` albo `MOCK: wg reguły`.
- Każda lista (usługi, poświadczenia, MCP) ma na kafelku ołówek i kosz (`TileActions`).

## 0.6.0 — 2026-11-26
- MCP: na liście „Importuj” (podwidok `/config/mcp/import`: wklejenie albo plik, podgląd serwerów, wybór akcji przy kolizji, uzupełnienie brakujących wartości, zatwierdzenie poleceń stdio) i „Eksport” (plik `mcpServers` bez sekretów). W szczegółach serwera „Eksport” pojedynczego serwera (`abpm.mcp/1`).

## 0.5.0 — 2026-11-24
- Karta parametru operacji: nagłówek z miejscem i nazwą, typ, miejsce i „wymagany” w jednym wierszu, opis, a wartości domyślne, stałe, dozwolone i zakres w zwijanej sekcji „Wartości i ograniczenia”.
- Kreator: kroki nad formularzem są klikalne (powrót do Definicji), „Wstecz” jest zwykłym przyciskiem, zły adres (definicji lub usługi) blokuje „Dalej” i pokazuje błąd przy polu. Źródła nazwane „Adres definicji”, „Plik definicji”, „Wklej definicję”, „Ręcznie (REST)”. Usunięto „Gotowa usługa”.
- Poświadczenia: zakres (scope) i odbiorca (audience) OAuth2 oraz miejsce klucza API (nagłówek lub query) i jego nazwa są widoczne bez trybu zaawansowanego.
- Operacja REST: `{parametry}` wpisane w ścieżce dodają się do listy jako wymagane parametry ścieżki, a parametr ścieżki bez klamer w adresie ma przycisk „Wstaw {nazwa} do ścieżki”.

## 0.4.2 — 2026-11-24
- Kreator usługi: krok jest w adresie (`?step=`), więc „Wstecz” przeglądarki cofa o krok kreatora.

## 0.4.1 — 2026-11-24
- MCP: narzędzia wbudowane w grupach „Budowniczy XBPM” i „Pamięć” (odczyt/zapis).

## 0.4.0 — 2026-11-24
- Ekran usługi w jednej kolumnie (połączenie, potem operacje). Parametr operacji edytuje się polami (typ, dozwolone wartości, zakres, domyślna, styl listy, wartość stała); schemat JSON tylko w widoku zaawansowanym. Kreator: „Gotowa usługa”.

## 0.3.3 — 2026-11-23
- Agentów używających serwera MCP pokazuje osobna karta powiązań pod formularzem.

## 0.3.2 — 2026-11-23
- Szczegóły serwera MCP pokazują agentów, którzy używają go bezpośrednio lub przez skill.

## 0.3.1 — 2026-11-23
- Widok MCP pokazuje zewnętrzne serwery na górze, narzędzia XBPM poniżej i układa sekcje w jednej kolumnie.

## 0.3.0 — 2026-11-24
- Ręczne usługi REST i formularz operacji ze schematami/przykładami odpowiedzi.
- Oddzielne ustawienia środowisk test/produkcja; w MCP można wyłącznie wybrać istniejące poświadczenie.
- Lista i szczegóły poświadczeń pokazują miejsca użycia.

## 0.2.0 — 2026-11-23
- Serwer MCP można zmienić (`/config/mcp/:serverId`, ołówek na liście); logowanie do serwera HTTP: bez, istniejące albo nowe poświadczenie utworzone w formularzu; klucz na liście przy serwerze z poświadczeniem.

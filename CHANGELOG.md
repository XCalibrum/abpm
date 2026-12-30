# Historia zmian

Wersje według [SemVer](https://semver.org). Do wydania 1.0 wersje `0.x` mogą zmieniać zachowanie bez
zgodności wstecz. Szczegóły modułów są w ich plikach `CHANGELOG.md`.

## 0.7.3 (2026-12-30)

- Czat z agentem jest też przy zadaniach oceny i zapoznania się: agent czyta i wyjaśnia, a decyzję podejmuje człowiek.
- Edytor strony ma tę samą ośmiornicę co inne ekrany.
- Pole „Asystent zadania” zniknęło z kroku procesu, agenta do pomocy wybiera się w czacie.
- Listy poświadczeń i usług wyzwalających wczytują się także wtedy, gdy któregoś sekretu nie da się odszyfrować.
- Dziennik pokazuje nazwę dodatku zamiast technicznego oznaczenia, a pusta strona mówi, że nie ma elementów.

## 0.7.2 (2026-12-30)

- Dane spoza firmy nigdy nie są poleceniem. Przebieg, który czytał pocztę, formularz albo stronę WWW, niczego sam nie usuwa: w procesie właściciel procesu dostaje zadanie „Usunąć?” i proces czeka, w rozmowie decyzja czeka na ekranie obcych danych w Przebiegach. Działa niezależnie od bariery.
- Taki przebieg nie ma też powłoki ani komend lokalnych, chyba że autor procesu włączy to w jego właściwościach. Uwaga: procesy i rozmowy, które czytają dane z zewnątrz i używają powłoki albo usuwają, zaczną się teraz zatrzymywać.
- Goście: wspólny katalog osób i grup w Konfiguracji. Usługa wskazuje gości i grupy, zaproszenia wysyłasz do zaznaczonych albo wszystkich.
- Tabele w odpowiedziach agentów, w wąskim miejscu jako karty.
- Dodatek bez własnego ekranu nie pokazuje już błędu wczytywania.

## 0.7.1 (2026-12-30)

- Strony: link publiczny, ramka, paczka i urządzenia są teraz w Usługach wyzwalających, usługa „Strona”. Istniejące linki i tablety działają dalej. Uprawnienia do strony otwierasz z edytora i z listy, a adresy dodajesz po jednym. Poświadczenia w usługach wyzwalających wybierasz w oknie z szukaniem.
- Aplikacja i Desktop w przeglądarce nie kasują sobie nawzajem pamięci podręcznej.
- Strony: paczka na własny serwer. Na ekranie linku publicznego pobierasz ZIP z gotową stroną i instrukcją, wgrywasz go np. na hosting z PHP (także do podkatalogu), a dane idą z XBPM albo przez most. Działa tylko pod adresami z listy, a wyłączenie linku publicznego wyłącza też paczkę.
- Strony: kiosk i urządzenia. Wybraną stronę instaluje się na tablecie jako osobną aplikację (nazwa i ikona strony, pełny ekran). Tablet łączy się jednorazowym kodem albo kodem QR, widzi tylko to, co w linku publicznym, wraca na start po bezczynności, sam odświeża dane i wraca po przerwie w sieci. Urządzenie można odwołać w każdej chwili.
- Strony: link publiczny dla gości i w ramce. Właściciel wybiera, co gość zobaczy i zrobi, a nowe lub zmienione elementy wymagają ponownego zapisania udostępnienia. Agent nie publikuje strony, która ma taki link.
- Strony: przycisk „Pomocnik” w edytorze. Piszesz, co ma być na stronie i jak ma działać, a agent ją składa (także dane i podstrony). Zmiany widać na płótnie i można je cofnąć, publikujesz sam. Model ustawia się w Ustawieniach, Modele AI.
- Strony: element „Style”. Wygląd strony opisujesz słowami, AI układa style z podglądem i cofaniem, podstrony przejmują go same. Model ustawia się w Ustawieniach, Modele AI.

## 0.6.2 (2026-12-28)

- Instalator Windows działa też uruchomiony z terminala PowerShell 7 na komputerze bez Node.js i Pythona (wcześniej przerywał się na sprawdzaniu pobranego pliku).
- Paczka dla Maców z procesorem Intel powstaje razem z pozostałymi.

## 0.5.8 (2026-12-28)

- Piloty z dodatku Pilot w XBPM Desktop i w przeglądarce (także przez most), z nowym zakresem uprawnień aplikacji. Aplikacja poprosi o ponowne logowanie.
- Dodatki mogą być serwerami MCP dla agentów, więc agent może naciskać przyciski udostępnionego mu pilota.
- Nowa oś czasu przebiegu: kolory i ikony kroków ze schematu, odtwarzanie, osobny tor puli systemowej.
- API danych: inne systemy pobierają rekordy obiektów (listy z filtrami, OpenAPI z typami pól, OAuth 2.0 client credentials, także przez most). API włącza się osobno na każdym obiekcie, a klientów zakłada w Ustawieniach. Uwaga: aplikacje czytające rekordy przez `data.read` też potrzebują włączonego API obiektu.
- Bariera na dane spoza firmy (domyślnie wyłączona, Ustawienia, zakładka procesów): tryb ostrzeżenia albo blokady z pytaniem do człowieka, gdy wartość z maila, formularza publicznego albo z sieci ma sterować adresatem, numerem konta, adresem URL, poleceniem czy zmienianym zasobem.
- Adresy stron są zdaniami po polsku i po angielsku (`/edytuje/proces/urlopy-3f2a91c4`, `/editing/process/urlopy-3f2a91c4`). Stare adresy dalej działają.
- Bliźniak procesu, etap 1 (domyślnie wyłączony, na razie tylko przez API): próba opublikowanego procesu w zamkniętym świecie, bez ruchu na zewnątrz, bez zmian w prawdziwych danych i z zegarem, który przeskakuje czekanie. Kroki agentów i wywołania usług są w próbie odrzucane z jasnym powodem.
- Limity tokenów obejmują też krótkie zapytania do AI (pomoc przy tekście, AI ścieżki systemowej, Doktor procesów). Po przekroczeniu widać powód, a krok procesu nie idzie dalej na pustej odpowiedzi. Usunięcie uruchomienia z historii nie odnawia limitu.
- Dziennik audytu nie rośnie od samego nasłuchu Kafki i RabbitMQ: użycie poświadczenia zapisuje się przy uruchomieniu konsumenta.
- Role użytkowników można dodawać, zmieniać i usuwać (Użytkownicy i grupy, zakładka „Role”).
- Konta z uprawnieniami, których zarządzający użytkownikami sam nie ma, nie może on zmieniać ani resetować mu hasła.

## 0.3.2 (2026-12-22)

- Katalog paczek MCP i integracji: aplikacje z przewodnikami (po sprawdzeniu sondą zostały te ze zdalnym serwerem MCP), strona paczki z opisem i listą zawartości, wybór gotowych paczek w formularzu serwera i w Ustawieniach, narzędzia Budowniczego (lista, szczegóły, instalacja, eksport, import), tryb bez internetu z buforem.
- Współdzielenie: katalog paczek z portalu jako osobny widok (kafelki i tabela, szukanie, filtr rodzaju, alfabet, strony), pojedyncze pliki zawijane w paczkę, paczki agentów tematycznych instalowane jako skill i agent.
- XBPM jako aplikacja przeglądarkowa (PWA): manifest, ikony, service worker i karta instalacji w Moich ustawieniach. XBPM Desktop w przeglądarce pod `/desktop/` (także przez most), z ekranem logowania bez historii i ustawień przed zalogowaniem. Okno aplikacji bez przełącznika ukrywania paska tytułu.
- Aplikacja na telefon, etap 0: klient `xbpm-mobile` ze stałym adresem zwrotnym, kanał procesu Telefon i funkcje telefonu w Aplikacjach zewnętrznych.
- Aplikacja na pulpicie: zadania i formularze rozstrzygane w aplikacji, rozmowy z agentami (lista, historia, odpowiedź na żywo, pliki), zadania dla osób i grup z parametrów Użytkownik i Grupa, strumień zmian zadań, motyw sezonowy w API.
- Edytor procesów: pool zastąpiony pojęciem Agent, zwinięty pool zostawia ikony kroków i widoczne przewody, nowy agent z nazwą wybranego agenta.
- Obiekty i strony: wyzwalacze rekordów (proces po utworzeniu i zmianie), procesy rekordu w widoku zaawansowanym, komponenty Zegar, Oś czasu i Chat z agentem, formularz rekordu i nazwane układy.
- Czat i wiedza: tagi rozmów, obrazy wyników agenta w odpowiedzi, źródło wiedzy z plików (PDF, DOCX, DOC, zdjęcia), odbiorcy treści także jako grupy.
- Listy: przełącznik kafelki i tabela zapamiętany osobno dla każdej listy, sortowanie po kolumnie przez kliknięcie nagłówka.
- Wykorzystanie AI: zapis zużycia per wywołanie CLI i dashboard administratora.
- Naprawy i porządki: kontrole CI zielone także na PostgreSQL (testy paczek z prawdziwym katalogiem, blokada klastra), kopie PWA poza kontrolą nagłówków licencji, zgodność importów między modułami z architekturą.

## 0.3.1 (2026-12-20)

- Języki i teksty interfejsu: moduł translations (dowolne języki, dwa główne, nadpisania tekstów), osobna zakładka Ustawień z dodawaniem w podwidoku i tekstami obok języka wzorcowego. Wartości pól w innych językach (agenci, procesy, usługi, obiekty, widoki, strony, przewodniki, formularze publiczne z `?lang=`) z tłumaczeniem przez AI.
- Wielowęzłowość (ADR-005): dzierżawy przebiegów, lider pracy w tle w bazie, przerwanie i podgląd z innego węzła, globalny limit równoległości do 100. Klaster sprawdzony na PostgreSQL i w Dockerze.
- Limity tokenów: zużycie na uruchomienie, limity użytkownika i domyślne na wykonawcę CLI, limit agentów systemowych, odmowa startu (429), karta w Ustawieniach i „Twoje limity” w Moich ustawieniach.
- Formularz w trybie rozmowy: kolejne pytania z historią budowaną przez serwer, limit pytań, kontakt ręczny, pliki wyniku, widok rozmowy także na stronie mostu.
- Salesforce i aplikacje zewnętrzne: gotowa aplikacja z komponentem, paczki Dane Salesforce i Salesforce dla programistów, komendy lokalne w paczkach, odświeżanie tokenu, `GET /api/ext/v1/tasks`, paczka „Ośmiornica na pulpicie”, globalne przełączniki integracji w Ustawieniach.
- Zadania: kolejka w jednym rzędzie, wyniki zadań z własną nazwą, opisem i komentarzami, pętla w procesie z prowadzeniem przez proces w Moich zadaniach.
- Eksport agenta w formacie dostawcy (ZIP dla Claude Code, Copilot, Cursor, AGENTS.md), okno eksportu z jednym przyciskiem Pobierz, pole `min_version` w każdym pliku.
- Wygląd: styl graficzny (klasyczny i neuro) jako ustawienie systemowe, motywy sezonowe, logo firmy, domyślny motyw organizacji z nadpisaniem w Moich ustawieniach, nowy ekran logowania i zgody aplikacji.
- Poświadczenia OAuth: odłączanie konta. Wiedza: katalog z prawem zapisu dla agenta. Historia dostępu do rekordu. Administrator odbiera użytkownikowi dostęp aplikacji.
- Bezpieczeństwo: wygasanie bezczynnej sesji, rotacja klucza sejfu, ochrona przed podłożonymi instrukcjami CLI, polityka ruchu wychodzącego dla API modeli i serwerów MCP, pola poufne związane z rekordem.

- Ustawienia, zakładka System: przełącznik „Uruchamiaj XBPM po restarcie komputera” (instalacja z kreatora). Stan czytany z systemu, więc widać też autostart dodany wcześniej. API `/api/autostart`, skrypt `installer/autostart.mjs`.
- Bezpieczeństwo: `/api/about` (wersja i historia) tylko po zalogowaniu.
- Interfejs: `react-router-dom` 7.18.8 (poprawki otwartego przekierowania i ReDoS w dopasowaniu ścieżek), `npm audit` bez podatności.
- Bezpieczeństwo: rotacja klucza sejfu `python -m app.key_rotation` (przeszyfrowuje poświadczenia, zmienne MCP, pola poufne obiektów, klucze OAuth, tokeny wyzwalaczy i sekret IdP na bieżący klucz), plik klucza poza katalogiem danych (`ABPM_SECRET_KEY_FILE`). Docker: api wierzy `X-Forwarded-For` tylko od nginx i mostu (stałe adresy w sieciach), nie od każdego.
- Bezpieczeństwo (drobne): `/api/health` pokazuje wersję i liczbę przebiegów tylko zalogowanym, nadzorcy węzłów i z
  tego komputera. Zdarzenia przebiegów i audyt maskują `klucz=wartość` i `X-API-Key:` w każdym tekście. Sieć
  100.64.0.0/10 liczy się jako prywatna.
- Bezpieczeństwo: bez logowania API odrzuca żądania obcych stron i obcych adresów (DNS rebinding), serwer
  deweloperski Vite 5.4.21 bez CORS i tylko pod adresem lokalnym. Nowa instalacja słucha domyślnie tylko na tym
  komputerze. Tokeny webhooków i formularzy w ścieżce są maskowane w dzienniku dostępu (uvicorn i nginx).
- Dwie paczki do pobrania: zwykła (kilka MB, biblioteki z internetu) i offline z OpenHands w środku. W zwykłej
  instalacji OpenHands jest opcją kreatora, pobieraną na życzenie.

## 0.1.7 (2026-12-17)

- API wyzwalacza Formularz może wołać skrypt z istniejącego portalu (lista stron z dostępem z przeglądarki, CORS),
  także przez most. Portal zachowuje swój front, a zamiast starego backendu uruchamia proces XBPM.

- Instalator dla Windows, Linux i macOS (`install.cmd`, `install.sh`): kreator w przeglądarce albo w terminalu,
  tryb bez pytań, autostart, aktualizacja z zachowaniem danych. Może też postawić sam most. Zainstalowaną aplikację
  serwuje jeden proces na jednym porcie (`ABPM_WEB_DIR`), bez Dockera i nginx. `ABPM_COOKIE_SECURE=false` pozwala
  na logowanie po HTTP w sieci wewnętrznej.

- Wyzwalacz „Formularz” udostępnia też API (REST z opisem OpenAPI) i może być dostępny z internetu przez most.
- Wyzwalacze z internetu: mała aplikacja `bridge/` (samo API) przekazuje webhooki, SOAP i tokeny OAuth do XBPM
  w sieci wewnętrznej. Przez most widać tylko usługi z włączoną opcją „Dostępna z zewnątrz”.

- Wersjonowanie z liczby commitów (start 0.0.1, co 10 commitów kolejna wersja) z historią po polsku i angielsku
  w `backend/app/versions.json`. Zastępuje numerację 0.1.0. Przycisk aktualizacji z GitHuba w Ustawieniach.

- Nazwa produktu XBPM (dotąd ABPM) i logo Calibrum. Nazwy katalogów, zmiennych `ABPM_*` i identyfikatora
  licencji bez zmian.

## 0.1.0 (2026-12-08)

Pierwsza wydana wersja.

- Agenci AI z bloczków, skille, wiedza, pamięć i sub-agenci.
- Procesy na kanwie z zadaniami dla ludzi, formularzami, podprocesami i wyzwalaczami.
- Obiekty i rekordy, strony z komponentami, wyniki zadań.
- Rozmowa z agentem i Narzędzia XBPM do budowania rozwiązań.
- Użytkownicy i uprawnienia, interfejs po polsku i angielsku.
- Licencja XBPM (bezpłatna niekomercyjna i komercyjna), lista bibliotek firm trzecich, karta „O programie”.

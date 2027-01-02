# CHANGELOG — F01 shell

## 0.36.0 (2027-01-02)
- Logowanie, tło i maskotka zapisu mają tryb fotorealistyczny w motywach z kompletem zdjęć.

## 0.35.0 (2026-12-31)
- Przyciski dodawania, edycji, importu i usuwania widzi tylko ten, kto ma uprawnienie do zmiany na danym ekranie (`writeRequiredFor`). Wcześniej odmowa pojawiała się dopiero po kliknięciu.

## 0.34.2 (2026-12-31)
- „Moje ustawienia”: odstępy między sekcjami, zwijane „Podstawowe informacje”, etykiety nad polami. Karta instalacji z ikonami XBPM i XBPM Desktop i krótszymi tekstami.

## 0.34.1 (2026-12-31)
- Długie menu przewija się we własnym polu i nie dokłada drugiego paska przewijania obok treści.

## 0.34.0 (2026-12-31)
- „Moje ustawienia”: przełącznik ośmiornicy z czatem.

## 0.33.0 (2026-12-31)
- Menu: „Goście” jako pozycja pod „Usługami wyzwalającymi”.

## 0.32.0 (2026-12-30)
- Menu Konfiguracja: „Goście” (`guest.manage`).

## 0.31.0 (2026-12-30)
- Styl „morze” na logowaniu i przerwie technicznej płaski jak „Pingwiny”: nocne morze, przygaszony wrak i flagi, kreskówkowa ośmiornica. Styl ołówka usunięty.

## 0.30.0 (2026-12-30)
- Styl „morze”: małe ośmiornice w przygaszonych kolorach, bez filtra ołówka. Ekran logowania bez zmian.

## 0.29.0 (2026-12-30)
- Styl „Pingwiny”: pingwin na logowaniu, przy zapisie i w przewodniku, scena Antarktydy na ekranach poza aplikacją (`shared/Penguin.tsx`, `shared/Antarctic.tsx`).

## 0.28.0 (2026-12-30)
- Ikona menu `talk` dla dodatku (Talker).

## 0.27.0 (2026-12-29)
- Ośmiornica i czat z agentem na każdym ekranie (moduł `view_assistant`).

## 0.26.2 (2026-12-29)

- „Usługi wyzwalające” widzi też osoba z samym `object.manage` (usługi „Strona”).

## 0.26.1 (2026-12-29)
- Kiosk (`/kiosk/…`) działa bez logowania (dostęp daje token urządzenia) i ma własny komunikat o braku sieci zamiast „Przerwy technicznej”.

## 0.26.0 — 2026-12-28
- Pozycja menu z pozycjami podrzędnymi (np. dodatki pod MCP) ma strzałkę, która płynnie je zwija i rozwija. Stan pamięta przeglądarka (`abpm.sidebar.folded`), a wejście na ekran podrzędny rozwija gałąź.

## 0.25.0 — 2026-12-27
- Ekran logowania w stylu „drony” ma duży omiatający radar, taki jak na podglądzie walki (`shared/radar.ts`), oraz własną scenerię: miasteczko z oświetlonymi oknami, wzgórza, księżyc i reflektory (`shared/town.ts`).

## 0.24.0 — 2026-12-26
- Licznik przy „Zadania” pyta tylko o liczbę (`/tasks?count=true`), więc nie urywa się na 200.

## 0.23.0 — 2026-12-26
- `main.tsx` używa `SentenceRouter` (moduł `links`) zamiast `BrowserRouter`, doszły trasy `__pending` i `__missing`.

## 0.22.0 — 2026-12-24
- Nakładki dodatków zamiast wbudowanej warstwy dyktowania.
- Warstwa dyktowania (XBPM Voice) przy polach.

## Niewydane
- Styl „morze”: ekran logowania i przerwy technicznej nie przycina komputera. Ołówek na morzu liczy shader na karcie graficznej (`shared/pencil.ts`) zamiast filtra SVG na całym ekranie, a morze rysuje się 30 razy na sekundę.
- Ekran logowania: nowa scena tonięcia po błędnym haśle (`sinkingShip.ts`). Żaglowiec w tej samej kresce co statki na horyzoncie dostaje wstrząs, przechyla się na dziób, schodzi pod falę z pluskiem i bąbelkami i opada w głąb (wcześniej płaska sylwetka spadała przez niebo).
- Styl „morze”: małe ośmiornice (pasek trybu procesu, zapis, prezentacja, nurkowanie) są rysowane tym samym ołówkiem bez przyssawek i plamek, z mniejszym drżeniem, więc nie robią się ziarnistą plamą (`octo-small`, filtr `abpm-pencil-small`).
- Menu i trasy sprawdzają uprawnienia podglądu (`*.view`), a tworzenie, import i publikowanie uprawnienia zmiany. „Usługi wyzwalające”, „Współdzielenie”, „Wykorzystanie AI” i rekordy obiektów mają własne uprawnienia. `can("x.view")` jest prawdziwe także przy `x.manage`.
- Ekran logowania w dwóch wyglądach: morze (wrak, statki, ośmiornica) albo klasyczna karta w stylu portalu z przełącznikiem konta domenowego (Ustawienia, Logowanie; preferencja przeglądarki, `shared/look.ts`, `LoginClassic.tsx`).
- Moje ustawienia: karta „Połączone aplikacje” (`ext_apps`).

## 0.21.1 (2026-12-17)
- Menu „Praca”: pozycja „Formularze” nazywa się teraz „Szablony” (EN „Templates”), bo trzyma szablony z danymi do wypełniania zadań. Teksty listy szablonów zmienione tak samo.

## 0.21.0 (2026-12-16)
- `ServerGuard`: gdy API nie odpowiada (potwierdzone na `/api/health`), całą aplikację zasłania widok „Przerwa techniczna”. Znika sam po powrocie serwera. Adres i wpisane dane zostają, a ekran bez zmian użytkownika wczytuje się od nowa.

## 0.20.0 (2026-12-15)
- `OceanBackdrop` dostaje prop `ships` (domyślnie `true`): `ships={false}` chowuje statki na horyzoncie — korzysta z tego strona hasła w module users. `OceanBackdrop` i `LoginOctopus` (z typem `OctoMood`) są teraz częścią publicznego API modułu (`index.ts`), więc inne moduły importują je bez deep importów.

## 0.19.0 (2026-12-14)
- Menu, trasy i odnośniki korzystają z jednych reguł dostępu (`useAccess`). Wpisany ręcznie adres bez uprawnienia pokazuje „Brak dostępu”. Start na pierwszej dostępnej pozycji menu. Ekran wymuszonej zmiany hasła. „Usługi wyzwalające” wymagają `service.manage`.

## 0.18.0 — 2026-12-14
- Menu „Praca”: pozycja „Formularze”.

## 0.17.1 (2026-12-14)
- Ośmiornica zapisu pokazuje konkretny komentarz operacji („Przeczytano", „Ponowne połączenie wyzwalaczy", „Otworzono rozmowę", „Zapisano szkic") zamiast ogólnego „Zapisane!", gdy cała partia żądań niesie jedną notkę i18n.

## 0.17.0 (2026-12-13)
- Ekran logowania: tło to realistyczne morze na canvasie (`OceanBackdrop.tsx`, rysunek w `shared/ocean.ts`): nad wodą niebo ze słońcem i statki na horyzoncie (kontenerowiec, kuter, jacht), pod wodą promienie światła, zawiesina, dno i ławice ryb. Strona domenowa płynnie przechodzi w zmierzch. Przy ograniczonym ruchu jedna nieruchoma klatka, w ukrytej karcie animacja stoi.
- Zostają: wrak z ośmiornicą na maszcie, flagi na pola, ster, tablica XBPM z logo i tonące statki po błędnym haśle. Ryby są nadal klikalne: kliknięta ryba i najbliższe uciekają w drugą stronę (kursor zmienia się w rączkę). Zastąpiły one rybki, rekiny i wieloryby z SVG (`LoginFish`, usunięte).
- Ośmiornica na logowaniu jest realistyczna (`realistic`: ceglasta skóra z łatami, złote oko z poziomą źrenicą i powieką, bez ust), a płaska wyspa pod statkiem to kawałek dna morskiego rozmyty na brzegach, z kamieniami i muszlą. Ośmiornica zapisu w rogu zostaje kreskówkowa.

## 0.16.0 (2026-12-09)
- Ośmiornica zapisu w lewym dolnym rogu: skacze podczas zapisu w tle, dymek pokazuje „Zapisuję…”, „Zapisane!” albo przyczynę błędu (każde żądanie zmieniające dane, także z przycisku Zapisz).

## 0.15.1 (2026-12-08)
- Pierwsze wejście na ekran logowania nie pokazuje już „Sesja wygasła”.

## 0.15.0 (2026-12-08)
- Ekran logowania: login lub e-mail, odnośnik „Nie pamiętasz hasła?”, gdy administrator na to pozwolił.

## Płynny przejazd i wspólne ryby (2026-12-08)
- Przejazd między kontem lokalnym a domenowym się nie tnie: na ten czas animacje obu stron stoją.
- Ryby są jedne dla obu stron i płyną przez ich granicę, zamiast znikać na krawędzi.

## Pamięć strony logowania (2026-12-08)
- Ostatnio wybrana strona (konto lokalne albo domenowe) jest w ciasteczku `abpm_login_page` i otwiera się od razu, bez przejazdu.

## Płynniejsze przewijanie logowania (2026-12-08)
- Przejście między kontem lokalnym a domenowym trwa dłużej i łagodniej rusza oraz hamuje.

## Ryby z głębi (2026-12-08)
- Ekran logowania: ryby nie pojawiają się nagle. Na starcie wyłaniają się z głębi, a spłoszone wracają zza krawędzi ekranu.

## Faktura ośmiornicy (2026-12-08)
- Ekran logowania: ośmiornica nie jest już przezroczysta, ma plamki na skórze i przyssawki na mackach. Kliknięta macka chowa się i wraca wolniej.

## Logowanie domenowe (2026-12-08)
- Przy włączonej domenie ekran logowania przewija się na drugą stronę: statek w innych barwach, deska z nazwą domeny pod XBPM. Konta domenowe bez „Zmień hasło”.

## 0.14.0 (2026-12-08)
- Znak Calibrum zamiast głowy robota (menu i ikona karty), nazwa produktu w aplikacji: XBPM.

## 0.13.0 — 2026-12-07
- Ekran logowania: każde błędne hasło topi statek. Sylwetka żaglowca pojawia się nad ekranem, przechyla się i powoli tonie za dnem (animacja `login-sink`, pozycja i tempo deterministyczne dla każdej próby). Jednocześnie tonie co najwyżej kilka statków, najstarsy rozpuszcza się w ciemności po skonczeniu animacji.

## 0.12.0 — 2026-12-07
- Ekran logowania: przełącznik języka PL/EN (`LocaleSwitcher`, prawy górny róg) — kontrolka `Segmented` (AGENT-COMMON §7), opcje generowane z rejestru `AVAILABLE_LOCALES` w `shared/i18n.ts`; wybór zapisuje się w localStorage (`abpm.locale`) i natychmiast reakuje w UI (`useLocale`). Etykiety opcji to endonimy z wielkim inicjałem — „Polski / English": spójny wygląd przełącznika, niezmienny przy przełączeniu i niezależny od locale przeglądarki (użytkownik zawsze znajduje swój język).
- `shared/i18n.ts`: rejestr locale + negocjacja z przeglądarką (`resolveLocale` na `navigator.languages` — frontendowy odpowiednik nagłówka `Accept-Language`: pełny tag → język → fallback EN) + hook `useLocale`; klucz `ui.language` w słownikach PL i EN. Dodanie nowego języka = jeden wpis w `AVAILABLE_LOCALES` + słownik.

## 0.11.0 — 2026-12-02
- Autoryzacja (ADR-001 D9): nowa bramka `AuthGate` obejmuje `<App/>` i podejmuje decyzję, co wyświetlić (logowanie / ładowanie / aplikacja), zanim `App` dowie się o sesji. Wygasła sesja (401) już nie „mignie" ekranem aplikacji — zamiast najpierw pokazać powłokę z zastępczym kontem i sekundę później wylogować, od razu wyświetlany jest ekran logowania.
- `CurrentUserProvider` dostarcza dodatkowo `needsLogin`, odróżniający brak sesji (pokaż logowanie) od trwającego pierwszego `/api/me` (pokaż ładowanie).
- Testy: nowy test regresji `AuthGate` (401 na `/me` → logowanie, bez powłoki); testy komponentowe z `renderApp(<App/>)` czekają (`findBy*`) na asynchroniczny render powłoki.

## 0.10.0 — 2026-12-01
- Ekran logowania: ośmiornica budzi się w nowym kolorze — paleta (ciało, macki, policzki, rączki, przyssawki) losowana jest raz przy wczytaniu strony, więc z każdym odświeżeniem jest inna.

## 0.9.1 — 2026-12-01
- Poprawka: przejściowy błąd `/api/me` (restart węzła API, 502, brak sieci) zostawiał aplikację bez użytkownika, czyli bez znaczka konta i wylogowania. Teraz zapytanie jest ponawiane, aż serwer odpowie.

## 0.9.0 — 2026-12-01
- Ekran logowania jako wrak statku: pola loginu i hasła na flagach masztu, ster loguje (kręci się w trakcie), logotyp namalowany na burcie, ośmiornica na rei. W tle więcej pęcherzyków oraz wraki statków i łódek na dnie.

## 0.8.0 — 2026-12-01
- Ekran logowania: podwodna scena (promienie, pęcherzyki, dryfujące bloczki procesu) i ośmiornica trzymająca kartę. Oczy śledzą kursor, przy haśle zasłania je mackami, po błędzie kręci głową, przy logowaniu podskakuje.

## 0.7.0 — 2026-11-25
- Przy „Zadania” znacznik liczby nowych wyników obok liczby otwartych zadań.

## 0.6.0 - 2026-11-25
- Menu: nowa sekcja „Monitoring” (Przebiegi przeniesione z „Praca”, Kolejka zadań).

## 0.5.0 — 2026-11-24
- Nawigacja: nowy ekran zaczyna od góry, „Wstecz” przeglądarki wraca na zapamiętaną pozycję przewijania.

## 0.4.0 — 2026-11-24
- Logowanie: brak sesji (401 `auth.required`) pokazuje ekran logowania zamiast aplikacji (poza `/public/*`), koniec sesji w trakcie pracy wraca do logowania z komunikatem. Menu użytkownika: zmiana hasła i wylogowanie. Pozycje menu są ukryte bez odpowiedniego uprawnienia (wykonawca widzi Przebiegi i Zadania); nowa pozycja Użytkownicy (`user.manage`).

## 0.3.0 — 2026-11-23
- Menu: sekcja „System” (Procesy, Agenci) · sekcja „Praca” (Przebiegi, Zadania — `/runs`, `/tasks`) · Konfiguracja · Ustawienia.

## 0.2.0 — 2026-11-22
- Bez górnego paska: logo w menu, konto (`UserMenu`) na dole menu.
- Przełącznik widoku zaawansowanego i motyw przeniesione do Ustawień (F02); usunięty `ThemeToggle`.

## 0.1.0 — 2026-11-22
- Układ z menu Procesy · Agenci · Konfiguracja (Usługi zewnętrzne, Poświadczenia, MCP) · Ustawienia.
- Globalny „Widok zaawansowany” (`AdvancedOnly`), motyw, bieżący użytkownik z `/api/me`.

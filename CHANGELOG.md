# Historia zmian

Wersje według [SemVer](https://semver.org). Do wydania 1.0 wersje `0.x` mogą zmieniać zachowanie bez
zgodności wstecz. Szczegóły modułów są w ich plikach `CHANGELOG.md`.

## Niewydane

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

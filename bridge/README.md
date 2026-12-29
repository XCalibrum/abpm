# XBPM Bridge

XBPM zwykle działa w sieci wewnętrznej, a usługi z chmury muszą jakoś wywołać jego webhooki. Bridge to mała,
osobna aplikacja (bez bazy, z interfejsem tylko dla publicznego formularza), którą wystawiasz na świat pod jednym adresem. Przekazuje
wywołania do XBPM, a XBPM wpuszcza tą drogą tylko usługi wyzwalające z włączoną opcją „Dostępna z zewnątrz”.

## Co jest dostępne przez most

| Adres | Do czego |
|---|---|
| `GET`, `POST /api/hooks/{token}` | webhook (i potwierdzenie adresu przez dostawcę zdarzeń) |
| `POST /api/soap/{token}` | odbiornik SOAP |
| `POST /api/oauth/token` | token dla klientów OAuth usług dostępnych z zewnątrz |
| `GET /api/oauth/jwks` | klucze publiczne tokenów |
| `GET /public/form/{token}` | publiczna strona formularza (serwowana przez most, bez reszty aplikacji) |
| `GET /public/x/{dodatek}/{token}`, `/api/public-x/{dodatek}/…` | publiczna strona dodatku, tylko gdy dodatek zgodzi się na dostęp z zewnątrz |
| `GET`, `POST /api/public-forms/{token}` | pola formularza i ich wysłanie |
| `GET /api/public-forms/{token}/answers/{event_id}` i `…/files/{artifact_id}` | rozmowa w formularzu: odpowiedź procesu i pliki jego wyniku |
| `…/api/public-pages/{token}…` | dane i działania strony publicznej z włączoną opcją „Dostępna z internetu przez most”. Samej strony HTML most nie serwuje: daje ją paczka strony wgrana na własny serwer (CORS z listy w XBPM) |
| `POST`, `OPTIONS /api/form-api/{token}`, `GET …/openapi.json` | API formularza i jego opis OpenAPI, także ze skryptu na stronie z listy usługi (CORS) |
| `GET /desktop/…` | strona XBPM Desktop (PWA) do zainstalowania na telefonie, tylko gdy administrator włączy „XBPM Desktop w przeglądarce przez most” (karta „Aplikacje zewnętrzne”) |
| `…/api/ext/v1/{push,tasks,files,agents,conversations,runs/…/events}` | reszta API aplikacji Desktop. Strumienie `…/events` idą na bieżąco |
| `…/api/ext/v1/objects…`, `…/api/ext/v1/data/openapi.json` | API danych: inne systemy pobierają rekordy (token klienta API z `…/api/ext/oauth/token`) |
| `GET /health` | czy most żyje |

Ścieżki są takie same jak w XBPM, więc u nadawcy zmienia się tylko host. Uwierzytelnienie działa jak bez mostu:
token w adresie, `Authorization: Bearer` (własny serwer OAuth albo XBPM) i podpis HMAC. Most nie przechowuje
tokenów ani sekretów, a w logach zastępuje token gwiazdkami.

## Uruchomienie

W Dockerze razem z XBPM (`npm run docker:up`) usługa `bridge` buduje się i aktualizuje razem z resztą. Osobno,
np. na serwerze w strefie DMZ:

```
docker build -t xbpm-bridge bridge/
docker run -d --restart unless-stopped -p 8190:8080 -e ABPM_BRIDGE_TARGET=https://xbpm.firma.lan xbpm-bridge
```

Lokalnie `npm run dev` uruchamia most na http://localhost:8190 i restartuje go po zmianie kodu.

Po stronie XBPM włącz most w Ustawieniach (zakładka System, „Wyzwalacze z internetu”) i wpisz tam jego adres
publiczny (np. `https://hooks.firma.pl`) albo ustaw `ABPM_BRIDGE_PUBLIC_URL`. Bez włączenia XBPM nie przyjmuje nic od
mostu, a przy usługach nie ma opcji „Dostępna z zewnątrz”. Przed mostem postaw serwer z TLS, bo sam most mówi po HTTP.

## Konfiguracja

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `ABPM_BRIDGE_TARGET` | (wymagana) | adres XBPM widziany z mostu |
| `ABPM_BRIDGE_HOST`, `ABPM_BRIDGE_PORT` | `127.0.0.1`, `8190` (w obrazie `0.0.0.0`, `8080`) | na czym słucha |
| `ABPM_BRIDGE_CA_FILE` | | certyfikat CA, gdy XBPM ma certyfikat firmowy |
| `ABPM_BRIDGE_TIMEOUT` | `30` | ile sekund czeka na XBPM |
| `ABPM_BRIDGE_MAX_BODY_MB` | `10` | największe żądanie |
| `ABPM_BRIDGE_RATE_LIMIT` | `600` | żądania na minutę z jednego adresu IP |
| `ABPM_BRIDGE_FORWARDED_ALLOW_IPS` | `127.0.0.1` | serwer przed mostem, którego `X-Forwarded-For` jest wiarygodny |

Po stronie XBPM ustaw `FORWARDED_ALLOW_IPS` na adres mostu (gdy stoi na innej maszynie). Bez tego XBPM widzi
wszystkich z internetu pod jednym adresem i limity logowania gości są dla nich wspólne.

Gdy XBPM nie odpowiada, most zwraca 502 albo 504 i niczego nie kolejkuje: ponowienie należy do nadawcy. Powtórzone
dostawy XBPM rozpoznaje po `Idempotency-Key`, `X-Event-Id` albo polu wskazanym w usłudze.

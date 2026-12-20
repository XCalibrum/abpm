# Wdrożenie wielowęzłowe (ADR-005)

XBPM może pracować na kilku węzłach API z jedną bazą PostgreSQL. Ten dokument opisuje wymagania i zachowanie.

## Wymagania

- **PostgreSQL** (nie SQLite). Pula to 10 plus 20 połączeń na węzeł, więc `max_connections` ustaw na co najmniej
  `liczba węzłów x 30 + zapas`.
- **Wspólny katalog danych** pod `ABPM_DATA_DIR` (`/data`): wolumen sieciowy (NFS) albo ten sam wolumen na jednym
  hoście. Trzyma pliki, katalogi przebiegów agentów i klucz szyfrowania.
- `ABPM_NODE_ROLE=auto` na każdym węźle. Lidera pracy w tle wybiera dzierżawa `background` w tabeli `node_leases`.
- Migracje wykonuje jedno zadanie (`migrate` w `infra/docker-compose.yml`), repliki startują z `ABPM_SKIP_MIGRATE=1`.

Start trzech replik: `docker compose -f infra/docker-compose.yml --env-file .env up -d --scale api=3`.
Przed replikami stoi nginx z adresem `api:8000` (DNS Dockera rozdziela ruch), a most kieruje ruch tak samo.

## Jak to działa

| Zagadnienie | Mechanizm |
|-------------|-----------|
| Praca w tle (zegary, wyzwalacze, indeksy, czyszczenie) | tylko lider, dzierżawa 30 s odnawiana co 5 s. Po śmierci lidera przejmuje inny węzeł w ciągu około 30 s |
| Przebieg agenta lub procesu | prowadzi go węzeł, który go rozpoczął (`owner_node`, `lease_until` odnawiane co 5 s). Porzucone przebiegi (wygasła dzierżawa) przejmuje lider (procesy wznawiają się, uruchomienia agentów kończą błędem „restart serwera”) |
| Obudzenie przebiegu po czasie, odpowiedź człowieka | warunkowy UPDATE, więc jedno obudzenie na przebieg |
| Przerwanie przebiegu | węzeł bez przebiegu zostawia `cancel_requested` w bazie, właściciel odczytuje je przy odnawianiu dzierżawy (do 5 s) |
| Podgląd przebiegu na żywo (SSE) | węzeł niebędący właścicielem dopytuje bazę co sekundę. Zapisane zdarzenia dochodzą, ciągłe strumienie tekstu (delty) widzi tylko węzeł właściciela |
| Limit równoległych uruchomień (`runtime.max_parallel_runs`) | liczony dla całego klastra, miejsce zajmuje się pod blokadą doradczą PostgreSQL. Delegacje do sub-agentów omijają kolejkę |
| Odświeżanie tokenów OAuth, przetwarzanie zdarzeń wyzwalaczy, synchronizacja źródeł wiedzy | blokada doradcza PostgreSQL na cały klaster (`app/core/locks.py`) |

## Granice i uwagi

- Limit prób publicznych formularzy (`RateLimiter`) liczy się osobno na każdym węźle.
- Sesja CLI agenta (`--resume`) leży w katalogu przebiegu na wspólnym wolumenie. Wznowienie na innym węźle działa,
  jeśli CLI na nim czyta ten sam katalog domowy agenta (`<data_dir>`), co wymaga wspólnego wolumenu.
- Pojemność planuj liczbą jednoczesnych uruchomień agentów (procesy CLI), a nie liczbą użytkowników.
- Tryb `npm run dev` (dwa węzły za proxy, `primary` i `standby`) działa jak dotąd, bez `auto`.
- Testy automatyczne obejmują logikę dzierżaw na SQLite.

## Próba na PostgreSQL (2026-12-20)

Trzy węzły API (`ABPM_NODE_ROLE=auto`, wspólny katalog danych) na PostgreSQL 17, migracja jednym przebiegiem
`alembic upgrade head`, atrapa Claude CLI. Bez Dockera i nginx (węzły wołane wprost).

| Scenariusz | Wynik |
|------------|-------|
| Start trzech węzłów | jeden lider w `node_leases` |
| Przebieg na A, podgląd SSE na B, przerwanie z C | `cancelled` po 3,6 s, strumień na B kończy się statusem |
| Limit 2, pięć przebiegów rozrzuconych po węzłach | najwyżej 2 `running` naraz, reszta `queued` |
| Kolejka na C, miejsce zwalnia się na A | przebieg z C rusza i kończy się po 2,6 s |
| Twarde zabicie węzła z przebiegiem | lider kończy przebieg błędem po 29,6 s |
| Twarde zabicie lidera | inny węzeł przejmuje pracę w tle po 25 s |

Próba znalazła błąd: lider kończył porzucone uruchomienia agentów tylko raz, przy objęciu pracy w tle, więc
przebieg węzła, który zginął później, wisiał jako „running”. Teraz robi to co 5 s (`runs.recover_loop`).

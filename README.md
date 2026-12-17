# XBPM

Aplikacja do tworzenia agentów AI z bloczków (rola, model, skille, narzędzia, wiedza, zasady)
i układania ich w procesy z udziałem ludzi.

[English version below](#english)

## Licencja

- **Bezpłatnie** do użytku niekomercyjnego (PolyForm Noncommercial 1.0.0): osoby prywatne, szkoły, uczelnie,
  fundacje i administracja.
- **Bezpłatnie** dla freelancera lub jednoosobowej firmy, która używa XBPM wyłącznie dla siebie.
- **120 EUR netto rocznie** za użytek komercyjny, bez limitu instalacji i użytkowników. Firma może przez
  30 dni oceniać XBPM bezpłatnie.

Wiążące warunki: [`LICENSE.md`](LICENSE.md) i [Licencja Komercyjna](docs/wydanie/LICENCJA-KOMERCYJNA.md).
Właściciel praw: Calibrum Sp. z o.o. Portal zgłoszeń komercyjnych jest w przygotowaniu.
Kod jest jawny (source-available). Biblioteki firm trzecich: [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md).

## Co potrafi

- Agenci z bloczków: rola, model, skille z narzędziami (usługi REST i SOAP, serwery MCP) i wiedzą, pamięć.
- Procesy na kanwie: zadania agentów, akceptacje i formularze dla ludzi, bramki, podprocesy, wyzwalacze.
- Własne obiekty z rekordami i strony z tabelami i wykresami.
- Rozmowa z agentem, który potrafi zbudować rozwiązanie na Twoją prośbę.
- Dziennik pracy AI, użytkownicy i uprawnienia, interfejs po polsku i angielsku.

## Wymagania

- Do instalacji nic. Gdy brakuje Node.js 20+ albo Pythona 3.12+, instalator pobiera ich wersje przenośne do
  katalogu `runtime/` (bez uprawnień administratora, z kontrolą sum SHA-256). Do pracy nad kodem: Python 3.12+, Node.js 22, npm.
- [Claude CLI](https://docs.claude.com/en/docs/claude-code) zalogowane na Twoje konto (`claude auth status`),
  potrzebne do uruchamiania agentów. Nie jest dołączane do XBPM. Alternatywą jest API zgodne z OpenAI (niżej).

## Instalacja

**Bez znajomości techniki:** pobierz z [najnowszego wydania](https://github.com/XCalibrum/abpm/releases/latest) plik dla
swojego systemu (`xbpm-win32-x64.zip`, `xbpm-linux-x64.zip` albo `xbpm-darwin-arm64.zip`), rozpakuj go i uruchom
`install.cmd` (Windows), `install.command` (macOS) albo `install.sh` (Linux).

Na serwerze albo komputerze z Windows, Linux lub macOS, w katalogu z kodem:

| System | Polecenie |
|--------|-----------|
| Windows | `install.cmd` (albo dwuklik) |
| Linux | `./install.sh` |
| macOS | `./install.sh` (albo dwuklik na `install.command`) |

Skrypt sprawdza Node.js 20+ i Pythona 3.12+ (brakujące pobiera do `runtime/`), a potem otwiera kreator w przeglądarce.
„Szybka instalacja” pyta tylko o hasło: XBPM działa na tym komputerze, sam dobiera wolny port i kładzie skrót na pulpicie.
„Własne ustawienia” są dla administratorów. Na serwerze bez pulpitu kreator działa w terminalu. Ustawia adres i port, katalog danych, bazę (SQLite albo PostgreSQL), hasło administratora, most
dla wyzwalaczy i autostart (Windows, systemd, launchd). Ponowne uruchomienie aktualizuje instalację i zachowuje dane.

```bash
XBPM_ADMIN_PASSWORD=... ./install.sh --yes --port 8100   # bez pytań, wszystkie opcje: --help
node installer/install.mjs --status                      # także --start, --stop, --restart, --uninstall
```

Konfiguracja leży w `xbpm.env`, dziennik w `xbpm.log` w katalogu danych. Po aktualizacji z Ustawień wystarczy
`--restart`. Instalacja po HTTP jest przeznaczona dla sieci wewnętrznej. Poza nią postaw przed XBPM serwer
z certyfikatem i podaj w kreatorze adres `https://`.

OpenHands (wykonawca dla modeli przez API zgodne z OpenAI, np. lokalna Ollama) jest opcją w kreatorze (`--openhands`
w terminalu), pobieraną z internetu do osobnego środowiska `backend/.venv-openhands`. Można go doinstalować później,
uruchamiając instalator ponownie. Paczka offline ma go w środku i instaluje zawsze.

### Serwer bez internetu i aktualizacje

W wydaniu na GitHubie są dwie paczki:

- `xbpm-<system>-<arch>.zip` (kilka MB): zwykła instalacja, biblioteki pobierane z internetu, OpenHands na życzenie.
  Do niej prowadzi strona pobierania.
- `xbpm-offline-<system>-<arch>.zip` (ponad 100 MB): dla serwera bez internetu, **zawiera już OpenHands** i koła
  Pythona. Wymaga tej samej wersji Pythona (major.minor), z którą ją zbudowano. Na serwerze musi być Node.js i Python.

Obie buduje `npm run pack:offline` na komputerze z internetem, na tym samym systemie co serwer docelowy. Wynik w
`dist-offline/` (z numerem wersji i bez, suma SHA-256 obok). Na serwerze rozpakuj ZIP i uruchom instalator.

```bash
node installer/install.mjs --update --from xbpm-offline-linux-x64.zip   # też adres https, suma z pliku .sha256 obok
```

Aktualizacja zatrzymuje aplikację, kopiuje kod, `xbpm.env` i bazę SQLite do `<katalog danych>/backups/<data>`,
podmienia kod, instaluje nową wersję i wykonuje migracje. Przy błędzie przywraca kopię i uruchamia poprzednią wersję.
Bazy PostgreSQL trzeba zabezpieczyć osobno (`pg_dump`).

## Praca nad kodem (bez Dockera)

```bash
npm run setup   # venv backendu, zależności, migracje
npm run dev     # API: http://localhost:8100, UI: http://localhost:5180
```

### Modele z API zgodnego z OpenAI (Ollama, vLLM, OpenAI) przez OpenHands

Agent z wykonawcą „API zgodne z OpenAI” działa przez [OpenHands SDK](https://docs.openhands.dev/sdk)
w osobnym venv. Serwer modelu podaje tylko adres API (Ustawienia), a działania (pliki, polecenia systemowe,
MCP) wykonuje OpenHands. `npm run dev` działa bez tego venv, a Ustawienia pokazują wtedy polecenie instalacji.

```bash
cd backend
python -m venv .venv-openhands            # Python >= 3.12
.venv-openhands/Scripts/python -m pip install -r openhands_worker/requirements.txt   # Linux: .venv-openhands/bin/python
# testy procesu roboczego
.venv-openhands/Scripts/python -m pip install -r openhands_worker/requirements-test.txt
.venv-openhands/Scripts/python -m pytest openhands_worker
```

## Docker (PostgreSQL)

```bash
cp .env.example .env    # ustaw POSTGRES_PASSWORD
npm run docker:up       # UI: http://localhost:8180
```

## Wyzwalacze z internetu

XBPM zwykle stoi w sieci wewnętrznej. Gdy webhooki wysyła usługa w chmurze, na świat wystawiasz tylko
[`bridge/`](bridge/README.md): małe API, które przekazuje wywołania usług oznaczonych jako „Dostępna z zewnątrz”.

## Rozwój

```bash
npm test        # pytest + vitest
npm run lint    # ruff, mypy, eslint, tsc, nagłówki i licencje
```

Zasady: [`CONTRIBUTING.md`](CONTRIBUTING.md). Architektura: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
Podatności zgłaszaj prywatnie: [`SECURITY.md`](SECURITY.md). Zmiany: [`CHANGELOG.md`](CHANGELOG.md).

## English

XBPM lets you build AI agents from blocks (role, model, skills, tools, knowledge, rules) and arrange them
into processes with humans in the loop: approvals, forms, gateways, subprocesses and triggers. It also has
custom objects, dashboard pages, a chat that can build solutions for you, and an activity log.

**License**

- Free for noncommercial use (PolyForm Noncommercial 1.0.0).
- Free for a freelancer or a one-person company using XBPM only for itself.
- EUR 120 net per year for commercial use, unlimited installations and users, 30-day free evaluation.

See [`LICENSE.md`](LICENSE.md). The Polish [Commercial License](docs/wydanie/LICENCJA-KOMERCYJNA.md) is binding.
Rights owner: Calibrum Sp. z o.o. The code is source-available.

**Install** (Windows, Linux, macOS): run `install.cmd` or `./install.sh`. A wizard opens in the browser, or in the
terminal on a server without a desktop. Missing Node.js 20+ or Python 3.12+ are downloaded as portable versions to
`runtime/` (no administrator rights). Agents need a logged-in Claude CLI (or an OpenAI-compatible API with OpenHands). For development: `npm run setup` and `npm run dev` (http://localhost:5180).

# ABPM

Aplikacja do tworzenia agentów AI z bloczków (rola, model, skille, narzędzia, wiedza, zasady)
i układania ich w procesy. Architektura: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

Właściciel praw: Calibrum Sp. z o.o. Zasady korzystania: [`LICENSE.md`](LICENSE.md) (bezpłatnie do użytku
niekomercyjnego, użytek komercyjny na osobnej licencji).

## Wymagania

- Python ≥ 3.12, Node.js 22, npm
- [Claude CLI](https://docs.claude.com/en/docs/claude-code) zalogowane na serwerze
  (`claude auth status`) — potrzebne od Fazy 2 do uruchamiania agentów

## Start (bez Dockera)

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

## Testy i lint

```bash
npm test        # pytest + vitest
npm run lint    # ruff, ruff format, mypy --strict, eslint, tsc
```

## Docker (PostgreSQL)

```bash
cp .env.example .env    # ustaw POSTGRES_PASSWORD
npm run docker:up       # UI: http://localhost:8180
```

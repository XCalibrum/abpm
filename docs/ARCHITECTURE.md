# XBPM — architektura

## ADR-001: stos, runtime agentów i granice (Bramka 0)

- **Status:** zaakceptowany (2026-11-22)
- **Kontekst:** XBPM tworzy agentów AI z bloczków i układa ich w procesy
  (`PLAN-REALIZACJI.md`). Działający kod referencyjny
  to `../xbpm`; chcemy przenosić z niego moduły 1:1 albo z adaptacją, więc stos
  ma być ten sam. Nowością jest wykonawca agentów (Claude CLI) i pamięć agentów.

### Decyzje

| # | Decyzja |
|---|---------|
| D1 | **Stos jak xbpm.** Backend: FastAPI (Python ≥ 3.12) + SQLAlchemy 2 (async) + Alembic + Pydantic 2. Frontend: React 18 + TypeScript + Vite + Tailwind. Baza: SQLite (`aiosqlite`) lokalnie, PostgreSQL 15 (`asyncpg`) w Dockerze. Zmienne środowiskowe z prefiksem `ABPM_`. |
| D2 | **Port `AgentRuntime`** (moduł A09) z implementacjami: `claude-cli` (domyślna i na start jedyna) oraz `openai-compatible` (później, na bazie xbpm `ai/transport.py`). Reszta systemu zna tylko port. |
| D3 | **Claude CLI w trybie nieinteraktywnym:** `claude -p --output-format stream-json --verbose` z `--model`, `--append-system-prompt`, `--mcp-config`, `--allowedTools`, `--resume <session>`. CLI jest zalogowane kontem użytkownika na serwerze, na którym działa XBPM. Przeznaczenie: użytek własny/wewnętrzny, nie usługa dla klientów zewnętrznych (warunki Anthropic). Wersja CLI zapisywana przy każdym uruchomieniu. |
| D4 | **Izolacja uruchomień:** każde uruchomienie agenta ma własny katalog roboczy (`var/runs/<run_id>/`); dozwolone narzędzia wynikają z konfiguracji agenta (`--allowedTools`); `--dangerously-skip-permissions` tylko w jawnie oznaczonym trybie, z wpisem do audytu. Każde wywołanie narzędzia trafia do audytu. |
| D5 | **Pamięć:** start — wyszukiwanie pełnotekstowe (SQLite FTS5 / PostgreSQL `tsvector`); druga faza modułu A12 — wektory `sqlite-vec` / `pgvector` z lokalnymi embeddingami (`fastembed`, bge-small, ONNX, CPU), bo Claude CLI ich nie udostępnia. |
| D6 | **XBPM jest serwerem MCP** (wzór: xbpm `mcp`): narzędzia `memory.search`, `memory.save`, `process.context` oraz narzędzia generowane z usług zewnętrznych. CLI dostaje je przez `--mcp-config` z tokenem przypisanym do uruchomienia (zakres: agent + uruchomienie). |
| D7 | **Repozytorium:** osobne repo git, niezależne od xbpm. |
| D8 | **Bez Redis/arq na start.** Kolejka i szyna zdarzeń w procesie API (jak tryb `dev` w xbpm), z limitem równoległości uruchomień agentów (A15). Redis + osobny worker dochodzą, gdy pojawi się potrzeba skalowania — interfejsy kolejki projektujemy tak, by to nie wymagało przebudowy. |
| D9 | **Logowanie później, zaprojektowane teraz:** każde API zależy od `current_user` (A03; stub zwraca użytkownika „admin”), encje biznesowe mają `owner_id`. Włączenie auth = podmiana implementacji zależności. |

### Środowiska

- `dev` — SQLite w `backend/var/`, kolejka w procesie, `npm run dev` (bez Dockera);
- `test` — SQLite w pamięci, Claude CLI zastąpiony nagranymi strumieniami
  (`stream-json`) w testach A09;
- `prod` — docker-compose: `api` + `frontend` (nginx) + `postgres`;
  `alembic upgrade head` przy starcie `api`.

### Konsekwencje

- Moduły xbpm (`core`, `audit`, `credentials`, `mcp`, `engine`, `human`…) da się
  przenosić bez zmiany stosu; zmienia się prefiks konfiguracji (`XPBM_` → `ABPM_`)
  i nazewnictwo.
- Serwer XBPM musi mieć zainstalowane i zalogowane Claude CLI; brak CLI to stan
  raportowany w Ustawieniach (A05), a nie błąd startu aplikacji.
- Równoległe agenty dzielą limit subskrypcji — limit równoległości jest
  konfiguracją systemu (A05), egzekwuje go A15.

## Strumień na żywo

Runtime publikuje globalny strumień metadanych uruchomień (`GET /api/live/stream`, SSE, `LiveHub` uzupełniany odczytem z bazy co 2 s, przy pustej sali co 30 s) dla widoku Zatoka, czatu i list odświeżanych na żywo. Strumień nigdy nie niesie treści rozmów ani wyników i nie woła modelu (zero tokenów, tylko zapytania do bazy).

## Wyzwalacze z internetu

`bridge/` to osobna, bezstanowa aplikacja przed XBPM w sieci wewnętrznej (np. w strefie DMZ). Przekazuje webhooki,
SOAP, tokeny OAuth i formularze (z własną stroną formularza) wyłącznie na `/api/bridge/…`, a tam XBPM wpuszcza tylko usługi wyzwalające z `config.external`.
Uwierzytelnienie nadawcy sprawdza XBPM, most nie zna tokenów ani sekretów ([README](../bridge/README.md)).

## Mapa modułów

```
core (config, db, errors, redaction)       — A01
 ├─ A03 identity ──── current_user (stub), owner_id
 ├─ A04 audit ─────── dziennik zdarzeń
 ├─ A05 settings ──── ustawienia systemowe, status Claude CLI
 ├─ A06 credentials ─ sejf poświadczeń
 ├─ A07 services ──── usługi zewnętrzne (OpenAPI/WSDL, systemy z dodatków przez `connectors.py`), SSRF
 ├─ A08 mcp_gateway ─ serwer MCP XBPM + narzędzia z usług
 ├─ A09 runtime ───── port AgentRuntime, claude-cli
 ├─ A10 agents ────── agenci z bloczków
 ├─ A11 chat ──────── rozmowa z agentem
 ├─ A12 knowledge ─── pamięć (FTS → wektory)
 ├─ A21 builder ───── narzędzia MCP „Budowniczy”: agent tworzy usługi, skille, agentów, procesy (uprawnienia inicjatora)
 ├─ A13 anonymizer ── maskowanie danych
 ├─ A14 processes ─── definicje procesów (poole, kroki)
 ├─ A15 engine ────── wykonanie procesów
 ├─ A16 human ─────── pytania/akceptacje człowieka
 ├─ A17 artifacts ─── wyniki kroków
 ├─ A41 effects ───── dziennik skutków w usługach zewnętrznych i poczekalnia, w której da się je zatrzymać
 ├─ A44 traces ────── ślady odczytów: wspólny wynik operacji read_only dla agentów jednego właściciela
 ├─ A46 immunity ──── pochodzenie danych: obce wartości, które sterują narzędziem
├─ A45 presence ──── „X edytuje” i znacznik zmian dla zdarzeń na żywo
│                   (konflikt zapisu edytorów: app/core/revision.py, `PUT ?base=`)
 ├─ A52 guests ────── goście z kodem jednorazowym (formularz i strona bez konta XBPM)
 ├─ A43 twin ──────── bliźniak: próba procesu w zamkniętym świecie (blokada wyjść w `app/core/world.py`)
 ├─ A48 autonomy ──── ciche przewidywanie decyzji człowieka i raport zgodności, bez wpływu na procesy
 ├─ A47 links ─────── rozwiązywanie adresów stron (nazwa i skrót identyfikatora), bez zależnych
 ├─ A18 connectors ── Jira, Confluence, Git, pliki
 ├─ A19 templates ─── szablony startowe
 ├─ A27 sources ───── wiedza z linków: konektory, indeks sekcji, wyszukiwanie dla agentów
 └─ A28 mail ──────── poczta wychodząca przez istniejące konto SMTP
```

Moduły komunikują się przez publiczne API (`__init__.py`), porty (`Protocol`)
wstrzykiwane w `backend/app/wiring.py` oraz eventy. Szczegóły:
[`AGENT-COMMON.md`](AGENT-COMMON.md). Status: `PROGRESS.md`.

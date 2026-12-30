# A46 — immunity (układ odpornościowy, etapy 1 i 2)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.4.0 · **Źródło:** nowy

## (a) Cel
Pokazać, w których procesach wartość spoza firmy steruje narzędziem: które wywołanie, który argument, skąd wartość.
Etap 1 obserwuje. Etap 2 to bariera na argumentach sterujących: `immunity.barrier` = `off`, `warn` (domyślnie od 2026-12-30), `block`.

## (b) Kontrakt
- **provides:** `Watch` (port `services.ToolWatch`), `report`, `for_process_run`, `for_agent_run`, encje `TaintFinding` i `TaintHold`,
  `decide_hold`, `waiting`, GET `/api/immunity/holds`, POST `/api/immunity/holds/{id}`,
  GET `/api/immunity/report`, `/api/process-runs/{id}/taint`, `/api/runs/{id}/taint`.
- **requires:** A03, A07 (port, `control_args`), A09 (`AgentRun`, `provenance`), A15 (`ProcessRun`, `StepRun`, `provenance`),
  A22 (`records.origin`), core (`taint`). **api_requires:** A03.

## (c) Jak działa
1. **Etykieta** (`app/core/taint.py`): zaufane < wewnętrzne < obce. Wartość złożona dostaje najgorszą, źródła się sumują.
   `confirmed` znaczy, że obcą wartość widział i przyjął człowiek (etykieta zostaje obca).
2. **Gdzie żyje etykieta:** krok procesu w `ProcessRun.state["taint"]` (`engine/provenance.py`), przebieg agenta w
   `agent_runs.taint` i `taint_sources` (`runtime/provenance.py`), rekord w `object_records.taint`.
3. **Źródła obce:** zdarzenie, formularz publiczny, wiadomość z poczty (API zewnętrzne), plik, WWW, zewnętrzny serwer MCP,
   wiedza z linków, usługa z ustawieniem „Dane z zewnątrz”, rekord z obcą wartością, błąd w zadaniu naprawy.
   Start ręczny, harmonogram i formularz za logowaniem są zaufane. Start aplikacją bez poczty także.
4. **Agent** ma jedną etykietę: najgorsze z tego, co dotąd przeczytał. Rośnie po każdym wyniku narzędzia, przechodzi na
   wznowioną sesję, na sub-agenta i z powrotem na rodzica.
5. **Argumenty sterujące** (`services/control.py`) są zgadywane z nazw i schematu: adresat, numer konta, adres URL,
   polecenie, ścieżka pliku, wskazanie zmienianego zasobu.
6. **Wywołania** (`via`): `step` krok „Wywołaj usługę” (etykieta każdego argumentu osobno), `gateway` brama MCP XBPM,
   `cli` narzędzia wbudowane CLI i `mcp` zewnętrzne serwery MCP (oba ze strumienia zdarzeń).
7. Wpis powstaje tylko dla obcego argumentu sterującego. Wartość: `redact(text=True)`, potem skrócenie do 200 znaków.
8. Raport grupuje po procesie, kroku, narzędziu i argumencie. Widać tylko przebiegi, które osoba może otworzyć.
9. Błąd obserwatora trafia do logu. Poza trybem `block` nie zmienia wywołania, w trybie `block` zatrzymuje je.

### Bariera (etap 2, `barrier.py`)
- Argumenty sterujące: zgadywane, człowiek poprawia w operacji (`control`). Za długie albo za głębokie argumenty liczą się
  jako sterujące w całości.
- `warn`: wywołanie idzie dalej, obserwacja dostaje werdykt, krok usługi dostaje notatkę.
- `block`: obca i niepotwierdzona wartość sterująca tworzy `TaintHold`. Krok usługi i krok agenta dostają zadanie
  akceptacji, rozmowy rozstrzyga właściciel albo administrator na `/runs/foreign`. Zgoda dotyczy dokładnie tych wartości
  w tym przebiegu (skrót), odmowa obowiązuje dla agenta do końca przebiegu.
- Narzędzia omijające bramę: przebieg obcy, z zewnętrznym MCP, z WebFetch albo WebSearch, albo z usługą „Dane z
  zewnątrz” rusza tylko z Read, Grep, Glob, bez zewnętrznych MCP (`agent_runs.barrier = sealed`). Przebieg z Bash, Write
  albo Edit (`open`) nie dostaje obcej treści z bramy. Copilot i Cursor nie ruszają jako `sealed`.

### Zawsze, niezależnie od bariery (`deletes.py`, decyzje właściciela 2026-12-30)
- **Usuwanie przy obcej treści** nie jest wykonywane przez agenta. Obejmuje `builder_delete_*`, odinstalowanie pakietu
  MCP, narzędzia dodatków z `effect=delete` (`BuiltinTool.destructive`), operacje usług z metodą DELETE (agent i krok
  „Wywołaj usługę”). Nowe narzędzie usuwające ustawia `destructive`.
- W procesie powstaje zadanie właściciela procesu (`Process.owner_id`, bez terminu), przebieg czeka. W rozmowie i w
  przebiegu poza procesem decyzja jest na `/runs/foreign` (właściciel przebiegu albo administrator). Czat na ekranie
  usuwa rekordy po swoich przyciskach w panelu (`view_delete`).
- Po zgodzie usuwa serwer (`app/deletes.py`) z prawami decydującego, ze sprawdzeniem wersji (rekordy i definicje XBPM,
  usługa w kroku). Narzędzia dodatków i wywołania DELETE agenta nie mają wersji. Zgoda jest jednorazowa.
- **Powłoka i komendy lokalne** (`Bash`, `cmd_*`) są zablokowane przy obcej treści, chyba że proces ma `foreign_shell`
  (rozmowy nie mają wyjątku). Obca od startu: brak `Bash`. Obca w trakcie: hak Claude CLI, u innych wykonawców
  wstrzymany wynik z bramy.

## (d) Granice — czego moduł i bariera NIE obejmują
- Agent z czystym startem i Bash z siecią może sam pobrać treść z WWW. XBPM nie wie, co przyszło, więc kolejne polecenia
  nie są strzeżone.
- Przepływ sterowania bez etykiety: gałąź albo decyzja wybrana na podstawie obcej wartości przechodzi.
- Zgadywanie argumentów może coś pominąć. Ratunkiem jest ręczne oznaczenie w operacji.
- Bariera pilnuje, kto steruje wywołaniem, nie czy treść jest prawdziwa. Zgoda obejmuje wartości sterujące, nie całą treść,
  a zamaskowanych sekretów zatwierdzający nie widzi.
- Tekst wklejony przez człowieka jest zaufany. Komentarze i notatki zapisane przez agenta z obcym kontekstem wracają jako
  wewnętrzne. Wyniki szukania w bibliotece (sam tekst) nie mają etykiety. Etykieta z pamięci i biblioteki ginie, gdy usunie
  się przebieg źródłowy.
- Etykieta rekordu dotyczy całego rekordu, nie pola, i nie znika po poprawce człowieka.
- Usługa bez „Danych z zewnątrz” daje wynik wewnętrzny, nawet gdy odsyła obcy argument.
- Wywołania usług z pól formularza (podpowiedzi, formularz publiczny) nie przechodzą przez barierę.
- Wstrzymania z kroku decyzji (bramka AI) widać tylko w raporcie.
- Usunięcie narzędzi z Claude CLI testy sprawdzają na `RunSpec`, bez prawdziwego CLI.
- Usuwanie ukryte w POST, SOAP albo kolejce (bez metody DELETE) i w zewnętrznych serwerach MCP (XBPM widzi je tylko w
  strumieniu) nie jest rozpoznawane. Zewnętrzny serwer MCP może też sam być powłoką.
- Przebieg zakończony błędem po prośbie o usunięcie nie pyta już nikogo (nic nie znika).

## (e) Kryteria akceptacji i testy
- [x] obca wartość w argumencie sterującym z kroku, agenta, narzędzia CLI, i brak wpisu dla zaufanych i dla samej treści
- [x] redakcja wartości, usunięcie przebiegu, błąd obserwatora bez wpływu na wywołanie
- [x] raport: grupy, strony, okres, 401 bez logowania, pusto i 404 dla obcej osoby, komplet dla audytora
- [x] bariera: ataki bezpośrednie i pośrednie (`tests/test_barrier.py`) i zwykłe sprawy bez zatrzymań
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/immunity`
- Propagacja: `modules/engine/tests/test_provenance.py`, `tests/test_taint.py`, `modules/services/tests/test_control.py`

## (f) Referencje
- `todo/przyszlosc/18-odpornosc-PLAN.md`, etapy 1 i 2

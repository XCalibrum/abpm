# A46 — immunity (układ odpornościowy, etap 1)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Pokazać, w których procesach wartość spoza firmy steruje narzędziem: które wywołanie, który argument, skąd wartość.
Etap 1 tylko obserwuje. Niczego nie blokuje, nie opóźnia i nie zmienia w przebiegu.

## (b) Kontrakt
- **provides:** `Watch` (port `services.ToolWatch`), `report`, `for_process_run`, `for_agent_run`, encja `TaintFinding`,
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
9. Błąd obserwatora trafia do logu. Pilnują tego `Watch`, `mcp_gateway/observe.py`, `runtime/outside.py` i silnik.

## (d) Granice — czego moduł NIE robi
- **Narzędzia wbudowane CLI i zewnętrzne MCP omijają bramę.** XBPM widzi je w strumieniu dopiero po decyzji agenta, więc
  blokada w bramie ich nie obejmie. Etap 2 musi uruchamiać agenta z obcymi danymi bez nich (lista narzędzi przy
  starcie) albo w kwarantannie. Etap 1 niczego w nich nie zmienia.
- Etykieta rekordu dotyczy całego rekordu, nie pola, i nie znika po poprawce człowieka.
- Pamięć agentów, wyniki dawnych przebiegów i biblioteka liczą się jako wewnętrzne, choć mogły powstać z obcej treści.
- Usługa bez „Danych z zewnątrz” daje wynik wewnętrzny, nawet gdy odsyła obcy argument.
- Przepływ sterowania bez etykiety: gałąź wybrana na podstawie obcej wartości nie jest obserwacją.
- Tekst wklejony przez człowieka jest zaufany.
- Nazwy narzędzi innych wykonawców niż Claude CLI są rozpoznawane częściowo (`runtime/outside.py`).

## (e) Kryteria akceptacji i testy
- [x] obca wartość w argumencie sterującym z kroku, agenta, narzędzia CLI, i brak wpisu dla zaufanych i dla samej treści
- [x] redakcja wartości, usunięcie przebiegu, błąd obserwatora bez wpływu na wywołanie
- [x] raport: grupy, strony, okres, 401 bez logowania, pusto i 404 dla obcej osoby, komplet dla audytora
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/immunity`
- Propagacja: `modules/engine/tests/test_provenance.py`, `tests/test_taint.py`, `modules/services/tests/test_control.py`

## (f) Referencje
- `todo/przyszlosc/18-odpornosc-PLAN.md`, etap 1

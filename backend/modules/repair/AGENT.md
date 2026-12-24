# A26 — repair (asystent napraw)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)
## (a) Cel
Większość błędów konfiguracji i danych rozwiązuje AI poola systemowego, a człowiek tylko zatwierdza na liście zadań.
AI nigdy nie wznawia procesu sama.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A05, A09, A13, A14, A15, A16, A20, core.

## (c) Jak działa
1. **Start ze zdarzenia** (`triggers.start_failure_hooks`): `engine.not_ready` albo `engine.bad_inputs` zamiast kończyć
   zdarzenie jako `failed` tworzy `RepairCase` (zdarzenie ma status `repair`). Ten sam odcisk (proces + kody uwag) dołącza
   zdarzenia do otwartej sprawy bez nowego zapytania do AI.
2. **Błąd w kroku** (`engine.failure_hooks`): przebieg zostaje `failed` ze znacznikiem `state.repair`, sprawa powstaje
   w tej samej transakcji. Pomijane: przebiegi obsługi błędów, podprocesy, błędy techniczne serwera, limit wznowień.
3. Analiza w tle (`runs.complete(purpose="process")`, dane przez anonimizator, treść zdarzenia oznaczona jako dane).
   `analysis.py` sprawdza odpowiedź bez AI: istniejąca ścieżka, typ, pewność obniżana (nazwa niepasująca: 70,
   wartość stała: 50, zła ścieżka: odrzucona).
4. Zadanie `repair` (A16) z formularzem z parametrów procesu (start) albo z pól do poprawy (krok). `prefill["$repair"]`
   niesie pewność, źródła i ostrzeżenia. Pole bez wartości od AI jest wymagane i puste.
5. Zatwierdzenie (`on_task_done`): start uruchamia proces z wartościami (`waive` uwag o parametrach startu), krok wznawia
   przebieg od kroku z błędem z `fixes` (`engine.resume_run(via="repair")`). Odrzucenie odrzuca zdarzenia albo przebieg.

## Doktor procesów (`doctor.py`)
Po `processes.doctor_after_runs` (10, 0 wyłącza) udanych przebiegach korzenia opublikowanej wersji lista procesów
pokazuje ikonę. Analizę zleca człowiek: materiał z przebiegów zbiera kod (narzędzia, tokeny, powtarzalność, przykłady
po anonimizacji), AI daje werdykt `improve` (polecenia kroków), `system_steps` (przeróbka przez agenta z
`repair.agent_id`) albo `not_enough`. „Zastosuj” zmienia tylko szkic. Jedna diagnoza na wersję (`RepairCase` rodzaju
`doctor`, nie pojawia się na liście napraw). API: `/api/repair/doctor[/{process_id}[/analyse|verify|apply|dismiss]]`.
`verify` (gdy diagnoza ma nowe polecenia kroków): do 5 ostatnich wykonań zmienianych kroków, nowe polecenie + dawne zadanie i zapisane
wyniki narzędzi, model domyślny bez narzędzi, potem jedno porównanie z dawnymi wynikami (`proposal.check`).
To przybliżenie, nie odtworzenie przebiegu. Planu przeróbki na kroki systemowe tak się nie sprawdzi.
Werdykt `code`: zwykłe zadanie agenta (bez akceptacji, pytań i drogi poprawki) zastępuje krok „Skrypt”.
`verify` liczy wtedy skrypt bez AI na stanie do 10 dawnych przebiegów, a model raz porównuje wyniki.

## (d) Granice
- Poprawki procesu: zadanie `repair_process` (uprawnienie edycji i publikacji), operacje `trigger_param`, `record_map`, `step_text`; trudniejsze zleca się agentowi (`repair.agent_id`), który zmienia tylko szkic.
- `repair.enabled` w Ustawieniach wyłącza asystenta (zachowanie jak dotąd). Limit 20 otwartych spraw na właściciela.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/repair`

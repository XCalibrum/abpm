# CHANGELOG — A46 immunity

## 0.4.0 (2026-12-30)
- Usuwanie przy obcej treści czeka na człowieka, niezależnie od `immunity.barrier`: `TaintHold.kind = delete` (migracja `0143`), moduł `deletes` z wykonawcami (`EXECUTORS`). W procesie zadanie właściciela procesu, w rozmowie `/runs/foreign`.
- Powłoka i komendy lokalne przy obcej treści są zablokowane (`shell_policy`, `shell_call`, `POST /api/immunity/shell/{run_id}`), chyba że proces ma `foreign_shell`. Audyt `immunity.shell_blocked` i `immunity.shell_removed`.

## 0.3.1
- Wynik `knowledge_relation_search` jest oznaczany jak treść wiedzy.

## 0.3.0 — 2026-12-27
- Etap 2: bariera na argumentach sterujących (ustawienie `immunity.barrier`: `off` domyślnie, `warn`, `block`), tabela `taint_holds` i kolumny `taint_findings.verdict`, `agent_runs.barrier` (migracja `0124`).
- `block`: obca, niepotwierdzona wartość sterująca wstrzymuje wywołanie do decyzji człowieka, z wpisami audytu `immunity.held`, `immunity.released`, `immunity.rejected`. `GET /api/immunity/holds` i `POST /api/immunity/holds/{id}`.
- Pamięć agentów, biblioteka i wyniki dawnych przebiegów niosą etykietę przebiegu, który je zapisał.

## 0.2.0 — 2026-12-26
- Doczytanie skróconej treści (`step_read`) nie zmienia etykiety przebiegu: ta treść ma ją od startu.

## 0.1.0 — 2026-12-26
- Układ odpornościowy, etap 1 (sama obserwacja): tabela `taint_findings` (migracja `0112`), port `ToolWatch`, raport obcych wartości, które sterują narzędziem, i obserwacje jednego przebiegu.

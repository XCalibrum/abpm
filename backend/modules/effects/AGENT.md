# A41 — effects (dziennik skutków)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy

## (a) Cel
Pokazać, co przebieg zrobił w usługach zewnętrznych: które operacje zapisu wywołał, z jakim wynikiem i czy taki
skutek da się kiedyś cofnąć.

## (b) Kontrakt
- **provides:** `Journal` (port `services.EffectJournal`), `for_process_run`, `for_agent_run`, encja `Effect`,
  GET `/api/process-runs/{id}/effects` i `/api/runs/{id}/effects`.
- **requires:** A03, A07 (port, `EffectCall`), A09 (`AgentRun`), A15 (`ProcessRun`, `StepRun`). **api_requires:** A03.

## (c) Jak działa
1. `ServiceGateway.call` zgłasza zamiar tuż przed wysłaniem, a wynik po odpowiedzi, dla każdego wywołania operacji, które ma `run_id`, nie jest `read_only` i nie jest
   odpowiedzią MOCK. To jedno miejsce dla agentów (MCP) i kroków `service_call`, także dla publikacji do brokera.
2. Wynik `done`: usługa odpowiedziała 2xx albo broker potwierdził. Wynik `uncertain`: każda inna próba, która wyszła albo
   mogła wyjść (limit czasu, zerwane połączenie, kod 4xx i 5xx, przerwanie). Błąd sprzed wysłania (złe argumenty,
   poświadczenie, zablokowany adres) nie jest skutkiem. Wpis jest `uncertain` od zapisu zamiaru, więc awaria API w trakcie
   wywołania zostawia go w tym stanie bez żadnego odzyskiwania.
3. Przebieg agenta w procesie dostaje też przebieg procesu i krok. Sub-agent dziedziczy je po przebiegu głównym.
4. Argumenty: najpierw `redact(text=True)`, potem skrócenie do 4000 znaków (`args_truncated`).
5. Błąd dziennika trafia do logu i nie zmienia wyniku wywołania (pilnuje tego `ServiceGateway`).
6. Klucze obce z `ON DELETE CASCADE`: usunięcie przebiegu usuwa jego skutki. Usunięcie usługi ich nie usuwa.
7. Lista przebiegu procesu obejmuje gałęzie, a lista przebiegu agenta sub-agentów. Dostęp jak do podglądu przebiegu.

## (d) Granice — czego moduł NIE robi
- Niczego nie cofa, nie opóźnia i nie blokuje (kolejne etapy planu).
- Nie widzi zewnętrznych serwerów MCP wołanych wprost przez CLI ani narzędzi wbudowanych (np. `send_email`).
- Nie zapisuje prób operacji z ekranu usługi, bo nie należą do żadnego przebiegu.
- Podproces to osobny przebieg z własną listą.

## (e) Kryteria akceptacji i testy
- [x] zapis z agenta i z kroku `service_call`, bez odczytów, MOCK i błędów sprzed wysłania
- [x] limit czasu i kod błędu jako `uncertain`, błąd dziennika nie przerywa wywołania
- [x] zamiar zapisany przed wysłaniem, awaria w trakcie zostawia wpis `uncertain`
- [x] redakcja i limit argumentów, usunięcie przebiegu, 404 na cudzy przebieg
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/effects`

## (f) Referencje
- `todo/przyszlosc/12-cofanie-PLAN.md`, etap 1

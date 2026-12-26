# A41 — effects (dziennik skutków i poczekalnia)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.3.0 · **Źródło:** nowy

## (a) Cel
Pokazać, co przebieg zrobił w usługach zewnętrznych: które operacje zapisu wywołał, z jakim wynikiem i czy taki
skutek da się kiedyś cofnąć. Wybrane skutki zatrzymać, zanim wyjdą.

## (b) Kontrakt
- **provides:** `Journal` (port `services.EffectJournal`), `for_process_run`, `for_agent_run`, encja `Effect`,
  GET `/api/process-runs/{id}/effects` i `/api/runs/{id}/effects`, `WaitingRoom` (porty `services.EffectHold` i
  `engine.Holds`), `ServiceSender`, GET `/api/effects/waiting`,
  POST `/api/effects/{id}/stop` i `/resolve`.
- **requires:** A03, A04, A07 (porty, `EffectCall`), A09 (`AgentRun`), A10, A14, A15 (`ProcessRun`, `StepRun`).
  **api_requires:** A03.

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

### Poczekalnia (`waiting.py`)
1. **Włączenie.** Domyślnie nic nie czeka. Włącza `hold_minutes` na operacji nieodwracalnej i w ustawieniach poczty (tylko
   wiadomości agentów). `skip_hold` na kroku procesu to wyjątek, także dla agenta pracującego w tym kroku. Agent z Budowniczym
   nie może poczekalni skrócić, wyłączyć ani ominąć (`builder/hold_guard.py`). Próba operacji
   z ekranu usługi i MOCK nie czekają.
2. **Raz albo wcale.** Stan zmienia wyłącznie warunkowy UPDATE: `waiting → sending` (`claim`, tuż przed wysłaniem),
   `waiting → stopped`, `waiting → unsent`, `sending → done | uncertain | unsent`. Nic nie wraca do `waiting`, więc nic nie
   wychodzi drugi raz. Bez zapisu `claim` nic nie wychodzi. To świadomy wyjątek od zasady, że błąd dziennika nie zatrzymuje
   wywołania.
3. **Awaria.** W trakcie czekania nic się nie dzieje, skutek leży w bazie. W trakcie wysyłki wygasa dzierżawa (ADR-005) i
   `sweep` ustawia `uncertain`. Spóźniona odpowiedź może to poprawić, dopóki nie zdecydował człowiek.
4. **Wynik niejasny** (brak odpowiedzi, 5xx) rozstrzyga człowiek przez `resolve`. Odpowiedź 4xx jest jednoznaczna. SOAP
   Fault przychodzi z kodem 500, więc też trafia do człowieka.
5. **Krok procesu** czeka na wynik, a zatrzymanie jest błędem kroku. **Agent** dostaje od razu numer i zakaz powtórki, bo
   minuty czekania nie mieszczą się w limicie narzędzia MCP. Proces nie czeka na skutek odłożony przez agenta.
6. **Przed wysłaniem** sprawdzane są ponownie: usługa i operacja (odcisk `scope`), poświadczenie, dostęp właściciela
   procesu, narzędzie w skillach agenta, a przy poczcie grupa, konfiguracja i domeny.
7. **Koniec przebiegu.** `failed` i `cancelled` zatrzymują czekające skutki w tej samej transakcji (z gałęziami), a `claim`
   sprawdza to jeszcze raz. Ukończony przebieg nie zatrzymuje skutków agenta.
8. **Dane.** Argumenty czekają zaszyfrowane (`payload`), znikają przy `claim` i przy zatrzymaniu. Odpowiedź dla kroku
   (`result`) znika, gdy krok ją przejmie. Na liście widać wersję po redakcji. Treść wiadomości widać tylko w czasie czekania.
9. **Próba (bliźniak)** nie dochodzi do poczekalni: bramy `effects.hold` i `effects.claim`.

## (d) Granice — czego moduł NIE robi
- Niczego nie cofa (kolejne etapy planu) i nie ma przycisku „Wyślij ponownie”.
- Nie widzi zewnętrznych serwerów MCP wołanych wprost przez CLI.
- Nie zapisuje prób operacji z ekranu usługi, bo nie należą do żadnego przebiegu.
- Podproces to osobny przebieg z własną listą.

## (e) Kryteria akceptacji i testy
- [x] zapis z agenta i z kroku `service_call`, bez odczytów, MOCK i błędów sprzed wysłania
- [x] limit czasu i kod błędu jako `uncertain`, błąd dziennika nie przerywa wywołania
- [x] zamiar zapisany przed wysłaniem, awaria w trakcie zostawia wpis `uncertain`
- [x] redakcja i limit argumentów, usunięcie przebiegu, 404 na cudzy przebieg
- [x] poczekalnia: wyścig z zatrzymaniem, dwa węzły, restart w czekaniu i w wysyłce, sekrety, uprawnienia
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/effects`

## (f) Referencje
- `todo/przyszlosc/12-cofanie-PLAN.md`, etapy 1 i 2

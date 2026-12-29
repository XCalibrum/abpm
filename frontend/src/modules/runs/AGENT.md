# F07 — runs (przebiegi procesów i zadania człowieka)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.36.0 · **Źródło:** nowy (wzór: xbpm `instances`, `tasks`).

## (a) Cel
Pokazać wynik procesu bez trybu zaawansowanego: co zrobił każdy agent, podsumowanie i linki; na co proces czeka
i odpowiedzieć człowiekowi (pytanie agenta, akceptacja, zadanie manualne).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** design_system, live (`LiveBoard`), forms, shell, agents, A15, A16, A17, chat.

## (c) Jak działa
1. `RunsPage`: lista przebiegów z plakietką statusu, filtrami (status, szukanie, a pod „Więcej filtrów” proces i okres) i odświeżaniem co 4 s, dopóki któryś trwa. Pod listą zwijane „Błędy startu poddane naprawie” (sprawy napraw bez przebiegu).
   `RunPage` ma kartę „Historia napraw” tego przebiegu (`RepairCases`).
2. `RunPage`: karta statusu; „Do zrobienia” (`TaskForm` dla otwartych zadań); „Wynik” (ostatni wynik + pliki i linki);
   „Przebieg” (kroki z agentem, statusem i rozwijanym „Co zostało zrobione”); dane wejściowe. Odświeżanie co 2,5 s
   przy trwającym przebiegu; „Przerwij”. Notatki techniczne kroków tylko w widoku zaawansowanym.
3. `TasksPage`: skrzynka otwartych zadań ze wszystkich przebiegów. Otwarte jest jedno zadanie (`?task=`), nad nim `TasksQueue` (pozycja, filtr po procesie, lista po 10). Niewysłane odpowiedzi trzyma `keep.ts`.
   Nad kolejką `TaskGroupsCard` pokazuje grupy zadań z jedną decyzją, a `TaskGroupPage` ich podgląd. Zaznaczenie obejmuje tylko sprawy pokazane na stronach, lista nie odświeża się sama.
4. `RunStartPage`: wybór gotowego procesu + dane wejściowe; z czatu (`?conversation=`) wpisuje transkrypt rozmowy.
5. `TaskForm`: błędy serwera (`params.field`) pokazuje przy polach formularza.
   `RunPlayer` to przebieg w czasie: `RunTimeline` to cienki suwak (wybór chwili, `timelineAxis` skraca czekanie) z przyciskiem odtwarzania, a `runTiming` liczy do wybranej chwili czasy kroków, przerwy i modele pul, które pokazuje `ProcessCanvas` (`timing`). Chwila `null` = koniec, a dla trwającego przebiegu „na żywo” (odpytywanie co 2,5 s).

5. Lista przebiegów i Dziennik na żywo odświeżają się zdarzeniami strumienia `shared/live` (start i koniec pracy agenta), a odpytywanie
   (4 s i 3 s) wraca, gdy strumień jest offline. Przy działającym strumieniu odpytywanie jest tylko siatką bezpieczeństwa (15 s).

6. `ActivityPage` (`/log`, menu „Dziennik na żywo”): jeden ekran dla całej pracy AI. Widok „Lista” to „Teraz” (pula miejsc, trwające i czekające z `/runs/queue`) i „Historia” z `/runs/activity` (przebiegi agentów i krótkie wywołania AI: pomoc przy tekście, naprawy, dane przygotowane w procesie), stronicowana po 50 (Poprzednie/Następne). Filtry: po co AI pracowała (procesy, rozmowy, naprawy, pomoc przy pisaniu, inne), wynik, wykonawca. Wiersz prowadzi do przebiegu procesu, rozmowy albo agenta. Widok „Zatoka” to `LiveBoard`. Dawne `/queue`, `/live` i `/repairs` przekierowują.

## (d) Granice
- Brak kanału na żywo (SSE) dla przebiegu — odpytywanie; podgląd pracy agenta w kroku — Faza 4.

## (e) Testy
- Komenda: `cd frontend && npx vitest run src/modules/runs`; sprawdzone w Chromium: proces z zadaniem manualnym od startu do wyniku.

## Punkty kontrolne
Stan linii liczy `RunPlayer` z kroków `checkpoint` na osi czasu i z `waiting_at`. Zadanie `checkpoint` obsługuje `CheckpointTask.tsx` (`task.prefill.$checkpoint`).

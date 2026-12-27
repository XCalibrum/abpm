# F06 — process_editor (edytor procesu z poolami)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.53.0 · **Źródło:** adaptacja — xbpm `frontend/src/modules/editor/canvas`: `layout.ts`
(rangi, tory, trasy, pętle), `PoolNode`/`BlockNode`/`WiresNode` (wygląd), `pointerDnd.ts` + `DragLayer`, `canvas.css`, `tests/flow-polyfills.ts`
(lista zmian: poole z definicji zamiast z typu bloku; bez pod-bloków, zwijania, schowka, cofania i przeciągania
regionów (bramka z gałęziami); cele przeciągania tylko punkty „+”; edycja kroku w podwidoku zamiast modalu).

## (a) Cel
Budowanie procesu z poolów agentów i kroków na kanwie, bez ręcznego rysowania grafu. Człowiek to opcja zadania
(dopytanie, akceptacja wyniku) — znaczki na karcie, przełączniki w ustawieniach kroku.

## (b) Kontrakt
**provides:** `ProcessesPage` (`/processes`), `ProcessCreatePage` (`/processes/new`), `ProcessEditorPage`
(`/processes/:id`), `PoolFormPage` (`/processes/:id/pools/:poolId|new`), `StepFormPage`
(`/processes/:id/steps/:stepId`), `StepFormBuilderPage` (`/processes/:id/steps/:stepId/form`), `ProcessCanvas`, `computeLayout`, `processApi` (typy i operacje na definicji).
**requires:** design_system, forms (`FormBuilder`), shell, agents (`AgentAvatar`), A14 (`/api/processes`), A10 (`/api/agents`), `@xyflow/react`.

## (c) Jak działa
1. Układ liczy `computeLayout(spec)` (czysta funkcja, deterministyczna): pool = pionowy pas, kroki w dół wg
   najdłuższej ścieżki od startu, rozgałęzienia na sąsiednich torach, zwroty do poprawki kanałem obok poola.
2. React Flow tylko wyświetla (węzły: pool, przewody, krok): kółko przesuwa, Ctrl+kółko i przyciski powiększają,
   „Dopasuj”, minimapa na szerokim ekranie. Start: szerokość dopasowana (najwyżej 100%), od góry procesu.
3. Przeciąganie wskaźnikiem (`pointerDnd`): rodzaj z palety albo istniejący krok (bramka — razem z gałęziami) na „+” (przejścia,
   pod krokiem bez drogi dalej i pod bramką, nad startem, pusty pool). Duch z opisem miejsca, dozwolone „+” pulsują,
   najbliższy w promieniu 56 px jest celem, Escape anuluje, przy krawędzi widok sam się przesuwa. Klik „+” → menu
   rodzajów wg poola; klik w palecie dopisuje na końcu. Zmiana = jeden zapis całej definicji (`PUT`, kolejka).
   Przeniesienie odłącza krok bez rwania procesu (wejścia → jego następnik) i wstawia go z tym samym id.
   React Flow wyłącza zdarzenia węzłów niezaznaczalnych — karty i „+” włączają je sobie (`pointerEvents: auto`).
3a. Strzałki: kotwice po prawej stronie karty (po najechaniu) — przeciągnij na inny krok albo kliknij kotwicę, potem
   krok (`connectSteps`): „dalej” (do wcześniejszego kroku z zadania/oczekiwania = powrót do poprawki / ponowienie,
   z bramki = kolejna gałąź), „gdy odrzucone” (zadanie z akceptacją). Klik w strzałkę → kosz (albo Delete).
4a. Każda zmiana układu jest animowana (pozycje węzłów, przewody przez CSS `d`, etykiety); `prefers-reduced-motion` wyłącza.
4. Klik w krok → podwidok z samą treścią kroku (nazwa; zadanie: dodatkowy focus + udział człowieka, obok `AgentSummary`;
   bramka: warunki gałęzi słowne (AI) albo z danych (`GateFields`); oczekiwanie: czas, ponowienie to strzałka — pool „System” zarządzany automatycznie);
   rodzaj, pool, przejścia i start widać i zmienia się na kanwie. Ikona w nagłówku poola → podwidok poola (nazwa tora pochodzi z agenta; opis agenta w podpowiedzi po najechaniu na pool).
   Bloczek startowy nad pierwszym krokiem (wyzwalacz: człowiek z czatu, zdarzenie, harmonogram cron) → podwidok
   `/processes/:id/start`; ołówek w nagłówku → właściwości procesu (`/processes/:id/properties`: nazwa, opis). Uwagi serwera: plakietka na kroku i zwijany znaczek z listą na kanwie.
4b. Wygaszanie ścieżek (`muting.ts`, `useMuted.ts`): oko na przewodzie przygasza ścieżkę od niego do końca albo do scalenia
   z widoczną ścieżką, suwak i „Pokaż wszystko” przy `+ − []`. Stan widokowy w pamięci przeglądarki, nie w definicji, działa też w podglądzie wersji.
   Układ: szczelina między rzędami rośnie z liczbą równoległych odcinków (`gapHeight`, `laneStep`).
4c. Bramka to jeden bloczek: „jedną drogą” (`gate`) albo „wszystkimi naraz” (`fork`). „Połącz” (`join`) nie jest w palecie:
    Gałęzie obu trybów to sekcje w kolorze strzałki (`BranchSections.tsx`). „Wszystkimi naraz” ma wybór w każdej:
    „Zawsze”, „Rozstrzyga AI”, „Warunki z danych”.
   `joins.ts` stawia go przy przełączeniu bramki i po każdej zmianie strzałek przesuwa na pierwszy wspólny krok gałęzi.
   Kolory kotwic: dalej niebieska, „gdy odrzucone” żółta (`--reject`), „gdy błąd” czerwona.
5. Usunięcie poola usuwa jego kroki; rodzaj poola zmienia się tylko, gdy pool jest pusty.

## (d) Granice — czego moduł NIE robi
- Nie uruchamia procesu (A15/F07), nie definiuje wejść procesu (Faza 3 p.14), nie pokazuje historii wersji.
- Bez cofania zmian i schowka; bramki nie przenosi się (zabrałaby gałęzie) — usuń i wstaw ponownie.

## (e) Kryteria akceptacji i testy
- [x] lista → nowy proces (podwidok) → kanwa; poole, kroki, start, plakietka uwag; uwaga/krok → ustawienia kroku
- [x] „+” na przejściu wstawia krok pomiędzy (menu wg poola); paleta i krok: przeciąganie wskaźnikiem z duchem, odmowa, Escape
- [x] w przeglądarce: klik w kartę otwiera krok, przeciąganie z palety i przenoszenie kroku (Playwright, zrzuty w trakcie)
- [x] układ: kolejność poolów, rangi, brak nakładania, determinizm, pętle i punkty „+” (`model.test.ts`)
- [x] wygląd sprawdzony zrzutami (jasny/ciemny, 1600×950) na prawdziwym API
- [x] wygaszanie ścieżek: reguła (`muting.test.ts`), oko, suwak, stan po ponownym otwarciu, podgląd wersji; Chromium: oba motywy, 390 px
- [x] odstępy przewodów: porty i odcinki w szczelinie (bramka 3 i 5 gałęzi), proces liniowy bez zmian (`model.test.ts`)
- Komenda: `cd frontend && npx vitest run src/modules/process_editor`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 3 p.12; AGENT-COMMON §7

## Punkty kontrolne
`checkpoints.ts` (reguły jak w backendzie, miejsca dla linii), `layout.ts` (kroki pod linią niżej, przecięcia), `CheckpointLines.tsx` (rysunek, etykieta), `useLineEditing.ts` (dodawanie, przeciąganie, strzałki), `checkpointView.ts` (zwinięte grupy i pętle), `CheckpointFormPage.tsx`. Linia z wnętrza zwiniętej pętli nie jest rysowana.

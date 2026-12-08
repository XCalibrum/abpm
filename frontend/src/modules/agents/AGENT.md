# F04 — agents (lista agentów, edytor z bloczków)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.9.2 · **Źródło:** nowy.

## (a) Cel
Lista agentów (jednakowe kafelki), strona agenta z kartami i biblioteka skilli oraz wiedzy wspólna dla agentów.

## (b) Kontrakt
**provides:** `AgentsPage` (`/agents`), `AgentCreatePage` (`/agents/new`), `AgentPage` (`/agents/:id`),
`SkillsPage`/`SkillFormPage` (`/config/skills`, `/config/skills/:id|new`), `KnowledgePage`/`KnowledgeFormPage`
(`/config/knowledge`, `/config/knowledge/:id|new`), `AgentAvatar` (kafelek z inicjałami), `Octopus` (ozdoba).
**requires:** design_system, shell, A10 (agenci, `/api/skills`, `/api/knowledge`), A08 (katalog narzędzi,
serwery MCP), A05 (domyślny model).

## (c) Jak działa
1. Lista: kafelek agenta ma akcję Duplikuj; szczegóły agenta nie zawierają akcji duplikowania.
   Kafelek pokazuje awatar z inicjałami w kolorze agenta, nazwę, rolę, model i liczbę skilli/narzędzi/wiedzy,
   bez uciętych wierszy metadanych.
2. Strona agenta = karty: Szczegóły (nazwa, rola, opis, model, pamięć, anonimizacja, kolor), Główne zadanie,
   Zasady i Forma wyniku (każda osobno na pełną szerokość), Skille i Wiedza (wybór z biblioteki przełącznikami),
   Narzędzia (usługi zewnętrzne, serwery MCP z zawężeniem do wybranych narzędzi; MCP wymagane przez wybrane
   skille są zaznaczone i zablokowane; wbudowane; pusta sekcja →
   odnośnik do dodania; narzędzia wybranych skilli oznaczone „potrzebne skillowi”). Zasady mają trzy grupy
   w edytorze `RichTextField`: punkt = zasada, podpunkty w jej treści.
   Zapis od razu po zmianie (pole tekstowe — po wyjściu z pola), kolejno, cała konfiguracja (`PUT`).
3. Nazwa agenta tylko w breadcrumbie; ośmiornica z boku karty Szczegóły (`aria-hidden`) — macki
   trzymają ikony możliwości; model: korona (Opus), nutka (Sonnet), błyskawica (Haiku); wiedza — mózg z żyłkami,
   skille — iskry, zapominalski — dymek „?”, anonimizacja — maseczka; delikatne animacje (bez `prefers-reduced-motion`).
4. Biblioteka: skill (instrukcje, potrzebne narzędzia, wymagane serwery MCP, wymagane źródła wiedzy,
   szablon wyniku), źródło wiedzy
   (katalog/adres/repo/tekst); adres/repo mogą wskazać istniejące poświadczenie. Runtime nie pobiera
   jeszcze zdalnych źródeł; poświadczenie jest przechowywaną konfiguracją. Usuwanie w nagłówku formularza,
   element używany przez agentów → komunikat z ich nazwami. Skill i wiedza pokazują agentów jako linkowaną
   listę w osobnej karcie pod formularzem.
5. Na żywo: liczniki trwających i czekających zadań (`useAgentActivity`) płyną ze strumienia `shared/live` (odpytywanie zostaje
   rezerwą i źródłem statystyk dobowych), kafelek agenta z trwającym uruchomieniem ma znacznik „Pracuje”. `Octopus` ma propsy
   `strike` (macka uderza w punkt) i `state` (`idle|aiming|hit`) dla Zatoki.
6. Widok zaawansowany: prompt systemowy z numerem wersji; wykonawca w karcie Szczegóły.

## (d) Granice — czego moduł NIE robi
- Bez uruchamiania agenta (czat — F05), bez szablonów (A19).

## (e) Kryteria akceptacji i testy
- [x] lista kafelków → nowy agent (podwidok) → strona agenta; wszystkie ustawienia w kartach, bez podwidoków
- [x] wybór skilla/wiedzy z biblioteki, narzędzi, modelu, pamięci, koloru, zasad — zapis od razu; błąd zapisu
- [x] biblioteka: nowy skill z narzędziami i serwerem MCP, MCP skilla zablokowany przy agencie, usunięcie używanego skilla, nowe źródło wiedzy
- [x] wiedza URL/repo może wybrać istniejące poświadczenie
- [x] prompt tylko w widoku zaawansowanym
- Komenda: `cd frontend && npx vitest run src/modules/agents`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.8; model pojęciowy „Agent”

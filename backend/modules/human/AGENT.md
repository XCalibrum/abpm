# A16 — human (zadania człowieka w procesie)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja — xbpm `human` (`service`, `responses`): idempotentne
tworzenie po kluczu kroku, walidacja odpowiedzi. Zmiany: bez ról/przypisań/eskalacji/plików/portalu; trzy rodzaje
zadań zamiast szablonów; formularz z A20.

## (a) Cel
Zatrzymanie procesu na pytanie agenta, akceptację wyniku albo zadanie manualne i zapis odpowiedzi człowieka.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A20, core.

## (c) Jak działa
1. `question` — agent z opcją `ask_human` dopytuje; odpowiedź = tekst (wymagany).
2. `approval` — człowiek akceptuje wynik (`approve`) albo odrzuca z uwagami (`reject`, tekst wymagany; przy `final`
   — po wyczerpaniu poprawek — uwagi są opcjonalne, odrzucenie zatrzymuje proces).
3. `manual` — formularz `Step.form`; odpowiedź walidowana przez A20 (typy, wymagane, opcje); nieznane klucze odpadają.
4. `create` jest idempotentne (krok + rodzaj + status `open`); `complete` zapisuje i audytuje, nie wznawia procesu —
   router po `commit` woła nasłuchiwaczy (`Container.task_listeners`), silnik A15 wznawia przebieg.
5. Zamknięte zadanie nie przyjmuje drugiej odpowiedzi (409), także przy dwóch równoczesnych (warunkowy `UPDATE`).
6. Przyjęcie (`claims`): „Biorę to” nie jest wymagane, ale zadanie przyjęte przez kogoś innego odrzuca odpowiedź
   (`human.claimed`). Wygasa po 30 min bez pulsu, przejęcie tylko ze wskazaniem, od kogo.
7. Lista ma strony (najwyżej 200). Kto widzi i kto rozstrzyga, liczy baza (`visible_where`, `decide_where`) przed
   stronicowaniem i przed każdym limitem. Nie filtruj zadań w Pythonie po `limit`.

## (d) Granice
- Zadanie z `world_id` (bliźniak, A43) widać i rozstrzyga się tylko w swoim świecie, przez moduł `twin`.
- Nie zna procesu ani agentów (A14/A15) — `run_id`/`step_id` to tylko znaczniki. Przydział: krok (`Step.assignees`) wskazuje osoby
  i grupy (`identity.groups`), a zadanie widzi je dodatkowo do osób z dostępem do procesu (`RUN_ACCESS` dostarcza silnik);
  `only` zawęża widok do wskazanych i administratora. Brak plików w odpowiedzi i eskalacji czasowej.

## (e) Testy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/human`

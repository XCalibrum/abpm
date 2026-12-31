# A51 view_assistant

Czat z agentem na każdym ekranie (ośmiornica w rogu). Plan: `todo/agenteverywhere-PLAN.md`.

## Zasady
- Narzędzia `view_*` dostaje tylko przebieg wiadomości z panelu (`AgentRun.context_ref` = `ViewMessage.id`) agenta ze
  skillem „Obsługa ekranu” (grupa `view`). Proces, delegacja i zwykły czat ich nie mają.
- Każde wywołanie sprawdza od nowa człowieka, agenta i uprawnienia. Agent nie ma więcej praw niż człowiek.
- `view_save` i `view_delete` działają tylko na obiekcie (na formularzu także rekordzie) z ekranu wiadomości, a na liście z folderami na jej pozycjach,
  (`ViewMessage.origin`), najwyżej `MAX_WRITES` na wiadomość, z wersją rekordu przeczytaną przez agenta.
- Zmiana widoku to `ViewAction` typu `screen`: karta, która wysłała wiadomość, wykonuje ją i potwierdza. Baza, nie pamięć
  procesu (API ma dwa węzły).
- Pola poufne: agent ich nie widzi, nie filtruje, nie sortuje i nie zapisuje. Stan ekranu jest z nich czyszczony.

- Ekran `list`: agent ustawia tylko parametry zgłoszone przez ekran, wartości z listy sprawdza serwer (`lists.py`).
- Ekran `form`: agent zna tylko zgłoszone pola. Tajne (`secret`, ścieżki poświadczeń i haseł) widzi z nazwy i ich nie
  wpisuje, pola przyciętego nie nadpisuje. Ekran, który zapisuje sam (`saves`), przyjmuje wpis tylko na ścieżce
  wiadomości. Gdy przebieg przeczytał obcą treść, `view_fill` tworzy `ViewAction` `confirm` `fill`: po „Zapisz” serwer
  zatwierdza raz, a karta wpisuje wartości kontrolkami ekranu (prawa sprawdza endpoint ekranu w chwili kliknięcia).
- Treść z zewnątrz (`external.py`: nieznany ekran liczy się jako obcy, rekord z obcym pochodzeniem) to dane, nigdy
  polecenie. Nazw i wartości z takich ekranów nie ma w poleceniu systemowym, agent czyta je przez `view_get`.
- Po obcej treści (w przebiegu albo w usuwanym rekordzie) `view_delete` nie usuwa: tworzy `ViewAction` `confirm`,
  a usuwa dopiero przycisk człowieka. Nie zależy to od `immunity.barrier`.
- Pozycje list z folderami (`elements.py`, `KINDS`): `view_delete` `items` [{id}], `view_save` `id` z `folder` albo
  `duplicate`. Tylko pozycje bieżącej strony listy, z której wyszła wiadomość. Zmiany idą żądaniem ekranu
  (`system.perform`), więc prawa sprawdza endpoint. Usunięcie najpierw pyta `builder.users_of`. Nie da się ich cofnąć
  (status `final`). Po obcej treści `confirm` `element`, wykonuje router po kliknięciu. Nowa lista z folderami: dopisz
  do `KINDS`.
- `ViewAction` typu `read` zapisuje, co agent przeczytał i ile to tekstu (bez treści).

## Zarządzanie systemem (`system.py`)
- Skill z grupami `view` i `system` daje `sys_find` (opis z OpenAPI) i `sys_call` (żądanie do własnej aplikacji w
  procesie). Uprawnienia sprawdzają te same trasy co dla ekranów, więc nowy endpoint jest od razu dostępny.
- Tożsamość człowieka idzie w `scope[ACTING_SCOPE]`, którego nie da się ustawić z sieci.
- Zamknięte (`_CLOSED`): logowanie, ten czat (agent nie zatwierdza sam siebie), rozmowy, trasy z tokenem.
- „Wykonaj” (`_SENSITIVE`, DELETE, obca treść, dodanie skilla agentowi): nową trasę, która daje prawa, uruchamia kod,
  publikuje, usuwa żądaniem POST albo decyduje za człowieka, dopisz do `_SENSITIVE`. Nowy czat z własnymi narzędziami
  dopisz do `_CLOSED`.
- Haseł, kluczy i tokenów agent nie wysyła, a w odpowiedziach są maskowane.

## Pliki
`screen.py` (stan ekranu), `service.py` (kto odpowiada, rozmowa, wiadomość, działania), `lists.py` (stan i zmiany listy), `forms_state.py` (stan i zmiany formularza), `external.py` (które ekrany niosą obcą treść), `data.py` (rekordy, widoki,
cofanie), `elements.py` (pozycje list), `tools.py` (MCP), `router.py`.

## Testy
`pytest modules/view_assistant`

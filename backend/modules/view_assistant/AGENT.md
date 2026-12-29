# A51 view_assistant

Czat z agentem na każdym ekranie (ośmiornica w rogu). Plan: `todo/agenteverywhere-PLAN.md`.

## Zasady
- Narzędzia `view_*` dostaje tylko przebieg wiadomości z panelu (`AgentRun.context_ref` = `ViewMessage.id`) agenta ze
  skillem „Obsługa ekranu” (grupa `view`). Proces, delegacja i zwykły czat ich nie mają.
- Każde wywołanie sprawdza od nowa człowieka, agenta i uprawnienia. Agent nie ma więcej praw niż człowiek.
- `view_save` i `view_delete` działają tylko na obiekcie (na formularzu także rekordzie) z ekranu wiadomości
  (`ViewMessage.origin`), najwyżej `MAX_WRITES` na wiadomość, z wersją rekordu przeczytaną przez agenta.
- Zmiana widoku to `ViewAction` typu `screen`: karta, która wysłała wiadomość, wykonuje ją i potwierdza. Baza, nie pamięć
  procesu (API ma dwa węzły).
- Pola poufne: agent ich nie widzi, nie filtruje, nie sortuje i nie zapisuje. Stan ekranu jest z nich czyszczony.

- Ekran `list`: agent ustawia tylko parametry zgłoszone przez ekran, wartości z listy sprawdza serwer (`lists.py`).

## Pliki
`screen.py` (stan ekranu), `service.py` (kto odpowiada, rozmowa, wiadomość, działania), `lists.py` (stan i zmiany listy), `data.py` (rekordy, widoki,
cofanie), `tools.py` (MCP), `router.py`.

## Testy
`pytest modules/view_assistant`

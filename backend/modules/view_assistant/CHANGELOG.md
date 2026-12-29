# CHANGELOG — A51 view_assistant

## 0.2.0 (2026-12-29)
- Narzędzia `view_get`, `view_set` i `view_open` działają na wszystkich listach (`params`, `lists.py`). Wartości sprawdza serwer z tym, co zgłosił ekran.

## 0.1.1 (2026-12-29)
- Poprawki po przeglądzie etapu 1: `view_open` nie otworzy stron publicznych i kiosku zapisanych inną wielkością liter, przez `..` albo `%`, ani ekranu zgody dla aplikacji zewnętrznych. Ekran po przejściu agenta jest przycinany do praw człowieka i niesie pochodzenie danych. Wartości pól ukrytych nie trafiają do agenta, a sortowanie po polu poufnym nie blokuje mu listy.

## 0.1.0 (2026-12-29)
- Czat z agentem na ekranie, etap 1: rozmowa z panelu, stan ekranu w wiadomości, narzędzia `view_*` dla listy i formularza rekordów, lista wykonanych zmian z „Cofnij”. Migracja 0140.

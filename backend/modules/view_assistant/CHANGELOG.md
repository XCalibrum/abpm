# CHANGELOG — A51 view_assistant

## 0.8.0 (2026-12-31)
- Przegląd bezpieczeństwa (etap 6): `sys_call` czeka na „Wykonaj” także przy publikacji, udostępnieniu strony, wystawieniu obiektu przez API, usuwaniu żądaniem POST, uruchomieniu agenta, limitach, usługach, gościach, skryptach kompilatora, instalacji paczki agentów i dodaniu agentowi skilla. Czaty asystentów edytorów i czaty na stronach są dla agenta zamknięte.

## 0.7.0 (2026-12-31)
- Czat na ekranie, etap 5: `view_delete` i `view_save` na pozycjach list z folderami (agenci, procesy, skille, wiedza, formularze, przewodniki, obiekty, strony, poświadczenia, MCP, usługi, wyzwalacze): usunięcie, przeniesienie do folderu i kopia (agenci i procesy), żądaniem ekranu z prawami człowieka. Element w użyciu zostaje, a agent mówi, co go używa. Po obcej treści wszystkie trzy czekają na przycisk.
- `sys_call`: odpowiedź bez treści (204) nie kończy się już błędem po wykonanym usunięciu.

## 0.6.0 (2026-12-30)
- Zdolność skilla „Zarządzanie systemem” (`system`, nadaje ją `settings.manage`): narzędzia `sys_find` i `sys_call` wołają całe API z prawami człowieka (`identity.deps.ACTING_SCOPE`). Zmiany wrażliwe, usunięcia i zmiany po obcej treści czekają na „Wykonaj” (`ViewAction` `confirm` `call`). Odmowy nazywają brakujące uprawnienie albo zdolność.

## 0.5.0 (2026-12-30)
- Ustawienie listy może przyjmować kilka wartości (`multi`, „a|b” albo po przecinku).

## 0.4.0 (2026-12-30)
- Ekran, który zapisuje od razu, po obcej treści nie odmawia: w panelu czeka „Zapisz” albo „Anuluj” z polami „było, będzie” (`ViewAction` `confirm` `fill`, `POST /actions/{id}/failed` przy nieudanym zapisie). „Anuluj” zamyka też nieudane. Agent dostaje w instrukcjach stan ostatnich próśb o potwierdzenie (same nazwy pól).

## 0.3.0 (2026-12-30)
- Czat na ekranie, etap 3: formularze (`kind: form`, `view_fill`, pola tajne tylko z nazwy), odczyt ekranu przebiegu, treść ekranów z danymi z zewnątrz oznaczana jako obca, usunięcie po obcej treści dopiero po przycisku człowieka (`/actions/{id}/confirm`), odczyty i koszt przy każdej odpowiedzi.

## 0.2.0 (2026-12-29)
- Narzędzia `view_get`, `view_set` i `view_open` działają na wszystkich listach (`params`, `lists.py`). Wartości sprawdza serwer z tym, co zgłosił ekran.

## 0.1.1 (2026-12-29)
- Poprawki po przeglądzie etapu 1: `view_open` nie otworzy stron publicznych i kiosku zapisanych inną wielkością liter, przez `..` albo `%`, ani ekranu zgody dla aplikacji zewnętrznych. Ekran po przejściu agenta jest przycinany do praw człowieka i niesie pochodzenie danych. Wartości pól ukrytych nie trafiają do agenta, a sortowanie po polu poufnym nie blokuje mu listy.

## 0.1.0 (2026-12-29)
- Czat z agentem na ekranie, etap 1: rozmowa z panelu, stan ekranu w wiadomości, narzędzia `view_*` dla listy i formularza rekordów, lista wykonanych zmian z „Cofnij”. Migracja 0140.

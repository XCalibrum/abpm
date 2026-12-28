# A50 harvester: agent powiązań wiedzy

Czyta w tle zakończone prace, które użyły wiedzy, i dopisuje powiązania (`sources.relations`). Nie jest agentem z listy agentów: użytkownik nie może go wybrać ani mu niczego zlecić.

## Przebieg
- Jednostki: udany przebieg procesu (bez prób w bliźniaku), rozmowa cicha od 15 minut (tylko nowe wiadomości), ręczne uruchomienie agenta. Delegacje i gałęzie należą do jednostki nadrzędnej.
- Czytane są tylko jednostki z wpisem w `knowledge_uses` z ostatnich 7 dni. Dopisać można wyłącznie do tych dokumentów i tylko takich, które właściciel pracy nadal widzi.
- Najpierw bez AI adresy MR i zgłoszeń (gdy przeczytano dokładnie jeden dokument), potem jedno zapytanie `runs.complete(kind="relations")` bez narzędzi. Limity: `agent_per_round`, `agent_daily_limit` (z dziennika AI) i systemowy limit tokenów.
- `knowledge_harvests`: jeden wiersz na jednostkę (dokąd przeczytano, co już dopisano). Usunięty wpis nie wraca. Po 3 nieudanych próbach materiał jest odpuszczany.

## Decyzje, których nie zmieniać bez właściciela
- Każdy wpis ma `limited_to` = właściciel pracy i `origin=system`. Dostęp agenta do wszystkiego nie jest zgodą na rozgłaszanie. Autor może sam udostępnić swój wpis (`relations.can_release`).
- Historia zadań nie ma tytułów ani treści (widzi ją osoba z `settings.manage`).

## Ograniczenia
- Wiedza tekstowa wstawiona wprost do instrukcji agenta (bez `knowledge_search` i `knowledge_read`) nie zostawia śladu użycia.
- Pamięć agentów i wyniki spoza przebiegów (np. sesje Claude na komputerze) nie są czytane.
- Każde przejście sprawdza wszystkie jednostki z ostatnich 7 dni; przy bardzo dużym ruchu warto zapisywać znacznik przy użyciu.
- Historia zadań nie jest czyszczona (inaczej ta sama praca mogłaby zostać przeczytana drugi raz).

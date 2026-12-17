Linia produkcyjna od zgłoszenia w Jirze do merge requesta. Co 5 minut XBPM sprawdza Jirę, a gdy jest coś do zrobienia, agent Senior developer realizuje zgłoszenie w Twoim lokalnym repozytorium i wystawia merge request do main.

## Co dostajesz

- dwa serwery MCP: Jira (Atlassian) i GitHub,
- źródło wiedzy z katalogiem Twojego repozytorium Git (wpisujesz ścieżkę na swoim dysku),
- skill „Zadanie z Jiry do merge requesta”, który ma dostęp do obu serwerów MCP i do repozytorium,
- agenta Senior developer, który dba o jakość i bezpieczeństwo kodu,
- proces „Zadania z Jiry”, który zakłada obiekt zadania, oddaje pracę agentowi i zapisuje, co dokładnie zrobiono,
- wyzwalacz co 5 minut i usługę zewnętrzną do Jiry, dzięki której samo sprawdzanie nie zużywa tokenów,
- obiekt „Zadanie developerskie” z historią pracy agenta,
- przewodnik, który prowadzi przez całą konfigurację.

## Jak to działa

- Wyzwalacz co 5 minut uruchamia proces.
- Proces pyta Jirę zwykłym zapytaniem REST, bez AI. Gdy nic nie czeka, kończy się od razu i nic nie kosztuje.
- Gdy jest zgłoszenie, powstaje zadanie w XBPM, a agent odbija się od main, tworzy gałąź feature/KLUCZ, robi zmianę, uruchamia testy, robi commit i wypycha gałąź.
- Agent wystawia merge request do main i dodaje w Jirze komentarz z linkiem.
- Opis zadania w XBPM dostaje podsumowanie: co i jak zrobiono.

## Dwa osobne poświadczenia

- Serwery MCP (Jira i GitHub) używają własnych tokenów, a każdy ma osobne poświadczenie.
- Usługa REST do Jiry ma trzecie, własne poświadczenie (e-mail i token API). Dzięki temu możesz jej dać węższe uprawnienia niż agentowi.

## Co musisz ustawić

- tokeny w trzech poświadczeniach,
- ścieżkę do repozytorium w wiedzy,
- adres Jiry w usłudze i klucz projektu w zapytaniu JQL w procesie,
- włączyć wyzwalacz, gdy próba na jednym zgłoszeniu się uda.

Przewodnik dołączony do paczki pokazuje każdy z tych kroków po kolei.

## Uwagi

- Agent pracuje bezpośrednio na Twoim repozytorium, więc zacznij od próbnego projektu. Nigdy nie pracuje na main i nie używa force-push.
- Zgłoszenia niejasne agent zostawia z pytaniem w Jirze zamiast zgadywać.
- Do pracy potrzebny jest Claude Code (plan Pro albo wyższy) albo inny wykonawca agentów.

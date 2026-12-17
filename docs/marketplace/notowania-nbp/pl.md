Aktualne kursy walut z Narodowego Banku Polskiego, zawsze o tej samej porze. XBPM pobiera tabelę A z publicznego API NBP, układa ją w czytelną tabelę, pokazuje w wyniku zadania i wysyła e-mailem.

## Co dostajesz

- usługę zewnętrzną do API NBP (bez klucza i bez rejestracji),
- skill i agenta Analityk kursów NBP, który buduje tabelę i wysyła wiadomość,
- proces „Kursy NBP” z parametrem „Adres e-mail odbiorcy”,
- wyzwalacz uruchamiający proces w dni robocze o 12:35, gdy NBP ma już tabelę,
- przewodnik, który pokazuje ustawienia poczty i prowadzi do uruchomienia.

## Jak to działa

- Wyzwalacz uruchamia proces, a ten wywołuje API NBP bez udziału AI.
- Agent zamienia odpowiedź w tabelę: kod, nazwa waluty i kurs średni w złotych, z numerem i datą tabeli.
- Tabela jest wynikiem zadania w XBPM. Ten sam układ trafia do e-maila jako tabela HTML.

## Co musisz ustawić

- w Ustawieniach, w zakładce Poczta: serwer SMTP, dane logowania i adres nadawcy,
- adres odbiorcy w bloczku startowym procesu,
- godzinę wyzwalacza, jeśli 12:35 Ci nie pasuje, i jego włączenie.

Przewodnik dołączony do paczki pokaże każde z tych miejsc w aplikacji.

## Uwagi

- NBP publikuje tabelę A w dni robocze. W weekendy wyzwalacz nie startuje.
- Do pracy agenta potrzebny jest Claude Code (plan Pro albo wyższy) albo inny wykonawca agentów.

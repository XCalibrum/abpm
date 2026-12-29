# view_assistant (UI)

Czat z agentem na każdym ekranie. Ekran, na którym agent ma coś zmieniać, woła `useAssistantView` ze stanem
(bez wartości poufnych), `apply` (tylko widok i formularz, bez zapisu) i `refresh`. Ekran z własnym czatem woła
`useOwnAssistant`. Zapisy robi serwer (A51), panel je wypisuje i cofa.

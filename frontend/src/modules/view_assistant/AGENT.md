# view_assistant (UI)

Czat z agentem na każdym ekranie. Ekran, na którym agent ma coś zmieniać, woła `useAssistantView` ze stanem
(bez wartości poufnych), `apply` (tylko widok i formularz, bez zapisu) i `refresh`. Ekran z własnym czatem woła
`useOwnAssistant`. Zapisy robi serwer (A51), panel je wypisuje i cofa.

## Listy
Każda lista woła `useAssistantList` (`shared/assistantList.ts`): parametry widoku (szukanie, filtry, sortowanie, strona,
zapisany widok), liczba, elementy strony i adres elementu. `FolderView` robi to sam. Parametry zmieniają wyłącznie
widok. `tests/lists.test.tsx` sprawdza trasy z `App.tsx` i psuje się, gdy nowa lista nie zgłasza stanu. Na ekranie jest
jedno zgłoszenie, więc ekran z zakładkami podaje zakładkę do listy w środku.

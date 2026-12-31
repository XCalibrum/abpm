# view_assistant (UI)

Czat z agentem na każdym ekranie. Ekran, na którym agent ma coś zmieniać, woła `useAssistantView` ze stanem
(bez wartości poufnych), `apply` (tylko widok i formularz, bez zapisu) i `refresh`. Ekran z własnym czatem woła
`useOwnAssistant`. Zapisy robi serwer (A51), panel je wypisuje i cofa.

## Formularze
Każdy ekran z `FormPage` woła `useAssistantForm` (`shared/assistantForm.ts`): pola z etykietami, `saves` gdy zmiana
zapisuje się sama. Hasła, klucze i tokeny tylko z `secret` (bez wartości). `tests/forms.test.tsx` psuje się, gdy nowy
formularz nie zgłasza pól i nie jest na liście wyjątków. Treść ekranu do czytania (strony, ustawienia) zbiera
`shared/outline.ts`, a to, czego agent nie ma widzieć, oznacza się `data-private`.

Po obcej treści zapis takiego ekranu czeka na „Zapisz” w panelu: `watchSaves` (`shared/saveStatus.ts`) sprawdza, czy
żądania przeszły, więc pole ekranu `saves` musi zapisywać przez `api()`.

## Listy
Każda lista woła `useAssistantList` (`shared/assistantList.ts`): parametry widoku (szukanie, filtry, sortowanie, strona,
zapisany widok), liczba, elementy strony i adres elementu. `FolderView` robi to sam. Parametry zmieniają wyłącznie
widok. `tests/lists.test.tsx` sprawdza trasy z `App.tsx` i psuje się, gdy nowa lista nie zgłasza stanu. Na ekranie jest
jedno zgłoszenie, więc ekran z zakładkami podaje zakładkę do listy w środku.

## Dodatki
Te same haki daje `window.XBPM.assistant` (`addons/sdk.ts`). Dodatek musi działać też bez nich (starszy XBPM).

## Jedna ośmiornica
Zadanie, edytor procesu i edytor strony mają własny czat i wołają `useOwnAssistant`, więc ekranowa ośmiornica
wtedy znika. Na ekranie jest zawsze jedna, a każda ma inny opis dla czytnika niż przyciski obok.

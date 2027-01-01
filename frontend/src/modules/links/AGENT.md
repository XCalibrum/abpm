# links (adresy stron jako zdania)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Każdy widok ma adres polski i angielski w formie zdania: `/edytuje/proces/urlopy-3f2a91c4`,
`/editing/process/urlopy-3f2a91c4`, `/dodaje/obiekt`, `/edytuje/rekord/anna-nowak-9b1532c6`.

## (b) Kontrakt
`SentenceRouter`, `MissingLinkPage`, `PendingLinkPage`. Serwer: `backend/modules/links` (A47).

## (c) Jak działa
1. Ścieżki z `App.tsx` są kanoniczne. `useLocation`, `useParams`, `Link` i `navigate` używają tylko ich.
2. `routes.ts` to jedyna tabela zdań, `translate.ts` tłumaczy w obie strony, `SentenceRouter` podpina to pod
   historię przeglądarki. Z zapytania do zdania przechodzi tylko wybór zakładki: `?tab=user` to
   `/przegladam/zuzycie/zakladka/uzytkownik` (podzakładki `cli` i `mail` to kolejny segment). Słowa są w `TABS`
   w `routes.ts`, nową zakładkę dopisz tam. Reszta zapytania i hash zostają.
3. Segment z identyfikatorem to `nazwa-skrót`. Rozstrzyga skrót (od 8 znaków), nazwa jest ozdobą. Zanim nazwa
   jest znana, adres ma pełny identyfikator. Nazwy trzyma pamięć karty (`nameStore.ts`), czyszczona przy zmianie osoby.
4. Stare adresy i drugi język działają zawsze. Podmiana na bieżący to `replaceState` z tym samym stanem wpisu.
5. Gdy osoba nie może zmieniać elementu, zdanie mówi „podgladam” zamiast „edytuje”.
6. Adres nie niesie treści poufnej (reguły w A47). Rekord na stronie ma cały identyfikator (dostęp daje strona).

## (d) Granice
- `/api`, `/public`, `/oauth`, `/addons`, `/desktop` i linki w wiadomościach bez zmian.
- Nie czytaj `window.location.pathname` (tam jest zdanie). Użyj `useLocation`.
- Budowniczy (`builder`): bez zmian. To sposób pokazywania adresu, nie funkcja tworząca zasoby, a
  `builder.link_for` zwraca ścieżki kanoniczne, które działają i same zamieniają się w zdania.

## (e) Testy
`cd frontend && npx vitest run src/modules/links` (pokrycie wszystkich tras z `App.tsx`, brak kolizji zdań,
tłumaczenie tam i z powrotem, router). Historię i wstecz sprawdza się w prawdziwej przeglądarce.

**Nowa trasa:** dopisz ją w `App.tsx` i w `routes.ts` (inaczej test czerwony). Nowy rodzaj elementu z własną
stroną wymaga też `Kind` w A47.

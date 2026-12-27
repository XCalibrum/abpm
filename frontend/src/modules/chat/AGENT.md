# F05 — chat (rozmowa z agentem)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.8.0 · **Źródło:** nowy.

## (a) Cel
Rozmowa z własnym agentem: wiadomości, załączniki, odpowiedź na żywo, wyniki (pliki, linki).

## (b) Kontrakt
**provides:** `ChatPage`, `streamRun`, `toolLabel`, `Markdown` (`shared/markdown.tsx`).
**requires:** design_system, shell, agents (`AgentAvatar`), A08, A09, A11, A17.

## (c) Jak działa
1. Podwidok `/agents/:id/chat[/:rozmowa]` z breadcrumbem „Agenci › agent”; lista rozmów z boku
   (od 768 px), „Nowa rozmowa”. Pierwsza wiadomość lub pierwszy załącznik zakłada rozmowę.
2. Enter wysyła, Shift+Enter — nowa linia; w trakcie odpowiedzi przycisk „Przerwij”.
3. Odpowiedź na żywo: SSE przez `fetch` (delty tekstu, narzędzia ze stanem); po `status`
   rozmowa jest wczytywana ponownie (wynik, artefakty).
4. Narzędzia jako „usługa · operacja” (z katalogu MCP) albo ludzka nazwa grupy wbudowanej.
5. Markdown bez `innerHTML`: tylko linki http(s) z `noopener`; HTML z odpowiedzi nie jest wykonywany.
6. Widok zaawansowany: model, tury, czas, koszt, wersja CLI pod odpowiedzią.
7. Mała scena (`ChatSea` z modułu `live`): jedna ośmiornica agenta i statki tylko tej rozmowy (`conversation_id`), między listą
   wiadomości a polem wpisywania, zwija się do zera bez aktywnego uruchomienia. Przycisk w nagłówku rozmowy i przełącznik w Ustawieniach, osobno dla konta
   (`abpm.chat.sea.<konto>`, domyślnie włączony). Lista rozmów odświeża się na `run.started` i `run.finished` agenta (`useLiveReload`).
8. Zlecenia dla sub-agentów (`Delegations.tsx`): pod odpowiedzią wpis na każde zlecenie (stan z `GET /api/runs/{id}/delegations`, zdarzenia `delegation` są sygnałem do odświeżenia). Na ekranie rozmowy (`SubRunBase`) otwiera podczat `…/sub/:przebieg` z breadcrumbem przez wszystkie poziomy, w `AssistantPanel` i `EmbeddedChat` rozwija się w miejscu. Podczat nie ma pola wiadomości ani przerywania.

## (d) Granice — czego moduł NIE robi
- „Uruchom proces” — Faza 3; historia „na czym agent pracował” — Faza 4.

## (e) Kryteria akceptacji i testy
- [x] nowa rozmowa → odpowiedź na żywo → wynik z narzędziami i plikiem do pobrania
- [x] błąd z instrukcją; szczegóły w widoku zaawansowanym; załącznik wysyłany z wiadomością; przerwanie
- [x] Markdown: listy, pogrubienie, kod, bezpieczne linki, brak wykonania HTML
- Komenda: `cd frontend && npx vitest run src/modules/chat`

## 0.2.0
- Nagłówek rozmowy: „Uruchom proces” → `/runs/new?conversation=<id>` (rozmowa staje się danymi wejściowymi procesu, F07).

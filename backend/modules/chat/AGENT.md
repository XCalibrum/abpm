# A11 — chat (rozmowa z agentem)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Rozmowa z własnym agentem z załącznikami i kontynuacją sesji (Faza 2).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A09, A10, core.

## (c) Jak działa
1. Rozmowa ma `session_id` i katalog `<data_dir>/runs/<rozmowa>/` (wspólny dla wiadomości —
   kontynuacja sesji CLI wymaga tego samego katalogu; odstępstwo od „katalog per uruchomienie”
   z ADR-001 D4 na poziomie rozmowy, izolacja między rozmowami zostaje).
2. Wiadomość → `RunManager.start(…, conversation_id, workdir_key, session_id, resume)`;
   `resume` tylko gdy któreś uruchomienie rozmowy ma zdarzenie `session` (CLI faktycznie ją założyło).
3. Załączniki → `attachments/<bezpieczna nazwa>`; wysłane z wiadomością dopisują się do promptu
   jako lista ścieżek, a uruchomienie dostaje `Read` (ograniczony przez `--restricted`).
4. Odpowiedź na żywo — SSE A09 (`/api/runs/{id}/stream`); wyniki plikowe — A17.
5. Rozmowa ze strony (A23, komponent „Chat z agentem”): `page_id`, `page_component`. Zakłada ją i wysyła wiadomości
   moduł stron (`create_for_page`, `send(..., via_page=True)`) po sprawdzeniu udostępnienia strony. Zwykłe API rozmów jej
   nie listuje, a wiadomość przez nie wymaga widoczności agenta.
6. Usunięcie rozmowy usuwa jej katalog (uruchomienia zostają w historii i audycie).
7. Tagi (`conversation_tags`): dowolne, kilka na rozmowę, prywatne jak sama rozmowa. Ustawiane całą listą w `PATCH`,
   filtr listy `?tag=` (którykolwiek), podpowiedzi z `GET /api/conversation-tags`. Zmiana tagów nie przesuwa rozmowy na liście.

## (d) Granice — czego moduł NIE robi
- „Uruchom proces” z czatu — Faza 3 (A15). Pamięć między rozmowami — A12.

## (e) Kryteria akceptacji i testy
- [x] jedna sesja CLI na rozmowę (`--session-id` → `--resume`); bez `--resume`, gdy sesja nie powstała
- [x] załączniki: bezpieczne nazwy, duplikaty, limit rozmiaru, `Read` przy wysyłce, blokada usunięcia wysłanych
- [x] blokada drugiej wiadomości w trakcie odpowiedzi; usunięcie rozmowy usuwa pliki
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/chat`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 2 p.10

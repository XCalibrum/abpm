# A32: comments (komentarze do elementów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (`todo/komentarze.md`).

## (a) Cel
Rozmowa przy elemencie (agent, proces, skill, wiedza, usługa, serwer MCP, usługa wyzwalająca, poświadczenie, szablon formularza, przewodnik). Treść z prostego edytora WYSIWYG.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03. API używa A30 (`sharing.ensure_view`).

## (c) Jak działa
1. Komentarze widzą i dodają osoby, które widzą element (`sharing.ensure_view`, cudzy prywatny element to 404). Zmienia i usuwa tylko autor.
2. Treść przechodzi przez `sanitize.clean`: dozwolone tylko `p br b strong i em u s ul ol li blockquote code pre a` (link tylko http, https, mailto), reszta wycinana.
3. Eksport elementu i paczki (A24) dołączają komentarze na życzenie (klucz `comments`: autor, treść, data); import dopisuje je do nowo utworzonego elementu, autorem w bazie jest importujący, podpis zostaje z pliku.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/comments`

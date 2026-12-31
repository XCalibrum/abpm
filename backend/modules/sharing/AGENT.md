# A30: sharing (udostępnianie)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (`todo/sharing.md`).

## (a) Cel
Kłódka na kafelku otwiera okno: zasób prywatny można przełączyć na publiczny (po upublicznieniu zależności) albo zostawić prywatny i wskazać użytkowników z dostępem.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A06, A07, A08, A10, A14, A19, A24, A29.

## (c) Jak działa
1. `identity.ResourceShare` (`resource_shares`) trzyma parę zasób + użytkownik. `principal_for` ładuje `Principal.shared_ids`, a `access.can_view`, `visible_clause` i `ensure_*` uznają je za widoczność (bez prawa edycji).
2. Zależności zasobu to `refs` z eksportu (`transfer.export_item`) ograniczone do rodzajów z widocznością. `details` zwraca prywatne, także pośrednie, od liści, z polem `mine` (czy użytkownik może je zmienić) i `blocked_by`.
3. `set_visibility(public)` odmawia (422), gdy bezpośrednia zależność jest prywatna.
4. `set_users` zastępuje listę osób, a nowym nadaje też dostęp do prywatnych zależności tego samego właściciela. Usunięcie zasobu zostawia nieszkodliwe wiersze w `resource_shares` (id jest unikalne).
5. `access_of` (`GET /sharing/access/{rodzaj}?user_id=`): elementy rodzaju dostępne dla użytkownika z powodem (`owner`, `direct`, `group` z nazwami grup, `public` tylko na życzenie), szukanie i strony po stronie serwera.

## (d) Granice
Strony mają własny model udostępniania (osoby i role). Obiekt nie ma zależności do upublicznienia (dwa obiekty w relacji blokowałyby się nawzajem). Poświadczeń agent (Budowniczy) nie udostępnia.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/sharing`

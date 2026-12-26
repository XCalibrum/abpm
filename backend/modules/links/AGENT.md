# A47 — links (rozwiązywanie adresów stron)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Adres strony jest zdaniem z nazwą elementu i początkiem identyfikatora (`/edytuje/proces/urlopy-3f2a91c4`,
tłumaczenie robi frontend `modules/links`). Ten moduł zamienia skrót na identyfikator i podaje nazwę.

## (b) Kontrakt
`resolve(session, principal, kind, ref)` i `KINDS`. API: `GET /api/links/{kind}/{ref}`, `GET /api/links?ref=kind:id`.

## (c) Jak działa
1. Dostęp dla każdego rodzaju to te same uprawnienia i funkcje, co w endpoincie szczegółów (`service.KINDS`).
2. Brak elementu, brak dostępu i niejednoznaczny skrót: jedna odpowiedź 404. Skrót ma co najmniej 8 znaków,
   liczą się tylko elementy dostępne dla pytającego.
3. Przebiegi próbne (`world_id`) i wyniki z nich nie mają adresów.
4. Nazwa trafia do adresu, więc: rekord tylko z pola tytułowego, które nie jest poufne, przebieg i wynik z nazwy
   procesu, rozmowa bez nazwy.

## (d) Granice
Nie tłumaczy ścieżek (robi to frontend) i nie zmienia danych. Nowy rodzaj elementu z własną stroną: dopisz
`Kind` z warunkiem dostępu i test, a trasę dodaj w `frontend/src/modules/links/routes.ts`.

## (e) Testy
`cd backend && .venv/Scripts/python -m pytest modules/links`

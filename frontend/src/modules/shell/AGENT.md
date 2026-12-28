# F01 — shell (układ, menu, konto, widok zaawansowany)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.2.0 · **Źródło:** adaptacja — xbpm `modules/shell` (`AppShell.tsx`: szuflada,
zwijanie, fokus), `shared/theme.ts`, `shared/useMediaQuery.ts`, tokeny `index.css`.
Bez logowania, licencji, języków i podpowiedzi.

## (a) Cel
Układ aplikacji bez górnego paska: menu boczne z logo **Procesy · Agenci · Konfiguracja (Usługi
zewnętrzne, Poświadczenia, MCP) · Ustawienia**, konto schowane na dole menu, globalny stan
„Widok zaawansowany” (przełącznik w Ustawieniach, F02).

## (b) Kontrakt
**provides** (`modules/shell/index.ts`)
- `AppShell` (trasa-układ z `<Outlet/>`), `NAV_GROUPS`
- `AdvancedViewProvider`, `useAdvancedView()` → `{advanced, setAdvanced}`, `<AdvancedOnly>`
- `CurrentUserProvider`, `useCurrentUser()` → `{user, can}` (z `GET /api/me`)

**requires:** design_system (`Switch`, `PageHeader`, `EmptyState`), API A03 (`/api/me`)

## (c) Jak działa
1. Menu boczne od 768 px (logo u góry, konto i zwijanie na dole); węższe ekrany — jedyny pasek
   z przyciskiem menu i logo, menu jako szuflada z pułapką fokusu i Escape.
2. Widok zaawansowany zapisany w `localStorage` (`abpm.advanced`); moduły ukrywają pola
   przez `<AdvancedOnly>` (ukryte, nie usunięte).
3. Konto: znaczek z inicjałami; nazwa i „Wyloguj” (gdy `auth_enabled`) dopiero po kliknięciu.
4. Ekrany nie powtarzają nazwy z menu — `PageHeader` daje tytuł tylko czytnikom ekranu.
5. Pozycje podrzędne (`nested`, dodatki pod pozycją menu) zwija i rozwija strzałka przy nadrzędnej
   (`NavItems.tsx`). W menu zwiniętym do ikon widać wszystkie.
6. Wszystkie pozycje menu mają już swoje moduły (F02–F06); pusty ekran przejściowy usunięty.

## (d) Granice — czego moduł NIE robi
- Nie zawiera logiki ekranów modułów ani własnych kontrolek (te są w `design_system`).
- Brak logowania (A03 stub) — `CurrentUser` dostanie wylogowanie po włączeniu auth.

## (e) Kryteria akceptacji i testy
- [x] menu w kolejności z planu, nawigacja między ekranami
- [x] brak górnego paska i widocznego tytułu ekranu; przełączniki nie w układzie
- [x] konto schowane na dole menu, rozwijane kliknięciem, Escape zamyka
- Komenda: `cd frontend && npx vitest run src/modules/shell`

## (f) Referencje
- PLAN-REALIZACJI.md: zasada 5, Faza 0 p.4

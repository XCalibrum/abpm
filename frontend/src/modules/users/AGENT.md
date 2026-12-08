# F10 — users (frontend)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · plan: todo/uzytkownicy.md

## (a) Cel
Administrator zarządza kontami i uprawnieniami: szablon roli nakłada zestaw, a pojedyncze uprawnienia można włączać i wyłączać.

## (b) Kontrakt
Strony: lista, konto, nowe konto, zmiana własnego hasła. API: `GET/POST /users`, `GET/PATCH /users/{id}`, `POST /users/{id}/unlock|reset-password`, `GET /permissions`, `POST /auth/password`.

## (c) Jak działa
Uprawnienia zapisują się od razu (`PATCH`). Wybór szablonu roli zastępuje ręczne zmiany. Konto administratora ma wszystkie uprawnienia (przełączniki zablokowane), a własnego konta nie da się wyłączyć. Nowe uprawnienie dopisz w backendzie (`PERMISSION_GROUPS`) i w `i18n.ts` (`perm.<nazwa>`).

## (d) Granice
Bez SSO, MFA i resetu hasła e-mailem.

## (e) Testy
`cd frontend && npx vitest run src/modules/users`

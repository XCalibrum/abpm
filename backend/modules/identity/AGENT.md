# A03 — identity (stub logowania)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.1 · **Źródło:** adaptacja — xbpm `modules/auth/deps.py`,
`Principal` z `modules/auth/service.py`, model `User` (bez haseł, sesji, ról i blokad).

## (a) Cel
Każde API zna bieżącego użytkownika (`current_user`), a encje mają `owner_id` — bez logowania,
ale tak, by włączenie logowania nie wymagało przebudowy (ADR-001 D9).

## (b) Kontrakt
**provides**
- `Principal` (`user_id`, `username`, `display_name`, `is_technical`, `permissions`; `can`, `require`)
- `Permission` (StrEnum `<zasób>.<akcja>`), `resolve_principal(session)`, `ensure_default_user(session)`
- encje: `User`, domieszka `Owned` (`owner_id` → `users.id`, indeks, `ON DELETE RESTRICT`)
- deps: `current_user`, `require(Permission)`
- API: `GET /api/me` → `{id, username, display_name, is_technical, permissions, auth_enabled}`

**requires:** core (db, errors)

## (c) Jak działa
- Logowanie domenowe (`idp.py`, `ldap.py`): hasło sprawdza IdP, XBPM go nie przechowuje. Tylko TLS. Konto JIT wiązane po `external_id`, nigdy po loginie. Rola domyślna nie może być administratorem. Hamulec prób jest w pamięci węzła.
0. Logowanie włącza `ABPM_AUTH_ENABLED=true`: `current_user` czyta token z `Authorization: Bearer` albo ciasteczka `abpm_session` (401 `auth.required`). Uprawnienia: administrator `*`, reszta z konta (`custom_permissions`) albo z ról. Role to encje (`roles.py`): wbudowane w kodzie (`ROLE_PERMISSIONS`), tabela `roles` trzyma własne i zmiany wbudowanych (`permissions = null` to zestaw z kodu, więc nowe uprawnienia dochodzą same). Kto nadaje rolę albo uprawnienie, musi je sam mieć. Szczegóły w CHANGELOG 0.4.0.
1. `resolve_principal` (stub, gdy auth wyłączone) zwraca użytkownika „admin” (tworzonego przy pierwszym użyciu)
   z uprawnieniem `*`.
2. `current_user` buforuje principal w `app.state` i ustawia `request.state.user`
   (szczegóły techniczne błędów dla kont technicznych).
3. Endpointy chronią się przez `require(Permission.X)`; stub ma wszystkie uprawnienia.
4. Encje biznesowe dziedziczą `Owned` i zapisują `owner_id = principal.user_id`.

## (d) Granice — czego moduł NIE robi
- Brak SSO/OIDC. Logowanie jest wersją nieprodukcyjną (bez MFA).

## (e) Kryteria akceptacji i testy
- [x] stub zwraca „admin” ze wszystkimi uprawnieniami; użytkownik tworzony raz
- [x] `require` odmawia 403 z komunikatem ludzkim, gdy brak uprawnienia
- [x] `GET /api/me` zwraca użytkownika i `auth_enabled=false`
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/identity`

## (f) Referencje
- PLAN-REALIZACJI.md: zasada 8, Faza 0 p.3; ADR-001 D9

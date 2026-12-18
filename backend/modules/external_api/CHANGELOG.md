# CHANGELOG A35 external_api

## 0.1.1 (2026-12-18)
- Kod autoryzacji i token odświeżający zużywane warunkowym zapisem: z dwóch równoczesnych wymian (dwa węzły,
  PostgreSQL, także SQLite) tokeny dostaje jedna, przy kodzie zgoda wydana nim przepada.
- Otwarty strumień SSE kończy się zdarzeniem `revoked` po odebraniu dostępu, zmianie hasła albo wyłączeniu konta.

## 0.1.0 (2026-12-18)
- Nowy moduł (migracja `0089`, tabele `ext_auth_codes`, `ext_grants`): OAuth 2.0 Authorization Code + PKCE dla
  aplikacji zewnętrznych, API `/api/ext/v1`, „Połączone aplikacje”, CORS z listy, trasy przez most.

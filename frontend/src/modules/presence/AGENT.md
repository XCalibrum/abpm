# F45 — presence (znacznik „X edytuje”)

Puls `PUT /api/presence/{kind}/{id}` co 15 s, gdy karta jest widoczna i ktoś przy niej pracuje (5 min bezczynności
kończy puls). Znacznik w akcjach nagłówka, nigdy jako okno ani baner. Testy: `vitest run src/modules/presence`.

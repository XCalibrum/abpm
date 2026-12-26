# F45 — presence (znacznik „X edytuje”)

Puls `PUT /api/presence/{kind}/{id}` co 15 s, gdy karta jest widoczna i ktoś przy niej pracuje (5 min bezczynności
kończy puls). Znacznik w akcjach nagłówka, nigdy jako okno ani baner. Testy: `vitest run src/modules/presence`.

`useVersioned({kind, id, load, adopt, dirty})`: `write` wysyła `?base=` po kolei, `conflict` i `stale` pokazuje `SyncNotice`,
`rebase` to „Zapisz mimo to”, `reload` to „Wczytaj nową wersję”. `dirty` chroni niezapisany tekst: formularze z „Zapisz”
używają `useTouched` (same refy, bez stanu w `onInput`), ekran z zapisem od razu `typingNow` i kolejki niezapisanych pól.
Nowy edytor zapisujący całość: `guarded` w routerze, `revision` w odpowiedzi, ten hak i wpis w `app/cooperation.py`.

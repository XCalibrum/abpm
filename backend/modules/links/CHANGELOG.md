# CHANGELOG — A47 links

## 0.2.1 — 2026-12-29

- Adres usługi „Strona” rozwiązuje się także z samym `object.manage`.

## 0.1.1 — 2026-12-26
- Elementy dodatków (`x.<dodatek>.<nazwa>`, z `find`) dostają w adresie nazwę i skrót.
- Test rodzajów adresów przycina wartości zastępcze do długości kolumny, więc przechodzi też na PostgreSQL.

## 0.1.0 — 2026-12-26
- Nowy moduł: rozwiązywanie identyfikatorów z adresów stron (`GET /api/links/{kind}/{ref}`, `GET /api/links?ref=`).

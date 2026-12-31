# CHANGELOG: sharing

## 2026-12-31
- Rodzaj `object`. Obiekty nie mają zależności do upublicznienia, a w zależnościach procesów, skilli i agentów są liczone.

## Niewydane
- Rodzaje z dodatków (`x.<dodatek>.<nazwa>`, `External`): elementy trzyma dodatek, dostępy osób i grup platforma.
- Rodzaj `library_file` (plik biblioteki): widoczność i dostęp wskazanych osób.
- `ensure_edit` (404 albo 403) do sprawdzeń przed zmianą dodatków elementu, np. ikony.
- `GET /sharing/access/{rodzaj}?user_id=…` (uprawnienie do zarządzania użytkownikami): elementy jednego rodzaju, do których ma dostęp użytkownik, z powodem (właściciel, wprost, grupa z nazwami, opcjonalnie publiczny), z szukaniem i stronami.

## 0.2.0 — 2026-12-24
- Rodzaj `folder`.

## 0.1.0 — 2026-12-15
- Dostęp wskazanych użytkowników do prywatnych zasobów (tabela `resource_shares`, migracja 0079, `Principal.shared_ids`). Widzi i używa, edytuje tylko właściciel albo administrator. Dotyczy agentów, skilli, wiedzy, procesów, usług, serwerów MCP, usług wyzwalających, poświadczeń i szablonów formularzy.
- Publikacja zasobu dopiero po upublicznieniu jego zależności (`GET /sharing/{rodzaj}/{id}` zwraca poddrzewo prywatnych zależności od liści).
- Dostęp nadany osobie obejmuje prywatne zależności tego samego właściciela. Wybór osoby: `GET /sharing/users` (szukanie, strony).

# CHANGELOG — A25 files

## 0.5.0 — 2026-12-18
- Ikonę elementu zmienia i usuwa tylko ten, kto może edytować element (`icons.ensure_can_edit`, strażnik `icons.GUARDS` wpinany w `app.wiring`, bez strażnika tylko administrator). Ikonę konta zmienia jego właściciel albo administrator. Narzędzie `builder_set_icon` idzie tą samą drogą.

## 0.4.0 — 2026-12-17
- `GET /api/files/{id}` sprawdza dostęp: autor, administrator, osoba z `object.manage` albo ten, komu plik pokazuje inny moduł (`READERS`, np. zadanie z formularzem rekordu). Reszta dostaje 404. Nowe `can_read` i `content_for`.

## 0.3.0 — 2026-12-15
- Biblioteka zdjęć (`/api/images`): wgrywanie, szukanie ze stronami, zmiana nazwy, usuwanie przez autora lub administratora, publiczny adres obrazu. Migracja `0076`.

## 0.2.0 — 2026-11-30
- Ikony elementów (`/api/icons`): mały obraz na kafelek, oryginał i kadr do ponownej edycji. Typ sprawdzany po bajtach, SVG odrzucane, limity 256 KB (ikona) i 4 MB (oryginał). Migracja `0051`.

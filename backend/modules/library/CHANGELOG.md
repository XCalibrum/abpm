# CHANGELOG — A37 library

## 0.1.2 (2026-12-28)
- `visible_by_ids`: pliki z podanych, które osoba widzi (powiązania wiedzy).

## 0.1.1 — 2026-12-27
- `GET /api/library/files` zwraca `folder_counts`, kafelek folderu liczy też pliki (wcześniej zawsze 0).

## 0.1.0 — 2026-12-24
- Encja `LibraryFile` (migracja 0107), własna kopia pliku w `<data_dir>/library/<id>`, hak po przebiegu agenta, jednorazowe dociągnięcie artefaktów i czyszczenie po czasie przechowywania.
- API `GET /api/library/files` (szukanie, źródło, daty, folder, sortowanie, strony), `GET/PATCH/DELETE /api/library/files/{id}`, `…/download`, `…/preview`, `…/text`.
- Uprawnienia `library.view` i `library.manage`, folder `library`, rodzaj udostępniania `library_file`.
- Ustawienia `library.max_file_mb` i `library.retention_days`.
- Grupa narzędzi agenta `library`: `library_save`, `library_search`, `library_read`.

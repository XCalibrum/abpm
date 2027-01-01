# CHANGELOG: A27 sources

## Niewydane
- 0.18.3: `rebuild_search`, czyli indeks słów od nowa po przeniesieniu danych do SQLite.
- 0.18.2: strona pobrana przez kilka nakładających się pozycji jest raz w wynikach wyszukiwania, na liście dokumentów i w liczniku.
- 0.18.1: praca agenta systemowego przy źródłach jest widoczna w dzienniku na żywo („Pobieranie wiedzy”). Przepis przeglądania ma listować tylko bezpośrednie podelementy.
- 0.18.0: `config.agent_hint`: wskazówki człowieka dla agenta układającego przepis MCP i usługi. Zmiana wskazówek kasuje zapisany przepis. Bez migracji.
- 0.17.0: w miejscu serwera MCP można wskazać usługę zewnętrzną (identyfikator usługi w `mcp_server_id`, narzędzia = włączone operacje). Ta sama lista serwerów dla dodatków (`Host.mcp_servers`) zawiera też usługi (`kind=service`). Bez migracji.
- 0.16.1: poprawka indeksu wyszukiwania: powstaje ponownie, gdy transakcja z jego pierwszym użyciem się nie udała.
- 0.16.0: powiązania z elementami XBPM (`process_run`, `conversation`, `library_file`, `record`), port `relations.ELEMENTS`, `GET /api/knowledge-elements` (wybór) i `GET /api/knowledge-work/{run_id}` (wiedza przy wyniku). Nazwę elementu widzi tylko osoba z dostępem do niego. Bez migracji.
- 0.15.0: zapis użycia wiedzy przez przebieg (`KnowledgeUse`, migracja `0131`). Wpis agenta w tle (`origin=system`) widzi tylko osoba, której praca to była; właściciel źródła widzi go bez treści i może usunąć.
- 0.14.0: powiązania podobne znaczeniem (tylko przy ustawionym modelu osadzeń, dla zapytań z kilku słów), wektory przy zapisie i zaległe w pętli źródeł. Migracja `0130`.
- 0.13.0: narzędzia agenta `knowledge_relation_add` i `knowledge_relation_search`, `knowledge_read` pokazuje powiązania dokumentu. Wpis z przebiegu, który czytał treść zawężoną, widzi tylko uruchamiający i właściciel źródła.
- 0.13.0: powiązania wiedzy (zgłoszenie, MR, skrypt, plik, odpowiedź) przypięte do źródła albo dokumentu, z szukaniem w obie strony. Widoczność jak źródła i dokumentu. Migracja `0129`.
- Limit tokenów przy kategoriach: treść zostaje w indeksie, pozycja pokazuje powód braku kategorii, a dokument czeka na następną próbę.
- Komunikaty widoczne dla użytkownika: koncept „Pool” zastąpiony „Agent” (komunikat błędu ścieżki AI odsyła do ustawienia o nowej nazwie „AI ścieżki systemowej”).

## 0.12.0 (2026-12-21)
- Źródło wiedzy „Pliki” (`kind: files`): wgrywanie wielu plików (PDF, DOCX, DOC, zdjęcia PNG/JPG/WEBP/GIF/BMP, pliki tekstowe), typ rozpoznawany po zawartości, tekst do indeksu (PDF po stronach, DOCX z nagłówkami i tabelami, DOC z tabeli fragmentów Worda, przy porażce czytelna uwaga), opis pliku w wyszukiwaniu, podgląd i pobranie oryginału, wersje (do 10) z podmianą i przywracaniem, usuwanie. Limity rozmiaru i rodzajów w ustawieniach źródła (`max_file_mb`, `file_types`). Migracja `0096`.
- Katalog na serwerze indeksuje też PDF, DOCX i DOC (zawartość musi pasować do rozszerzenia).
- `knowledge_read` dla zdjęcia z bazy wiedzy dołącza obraz do obejrzenia przez model.

## 0.11.1 (2026-12-14)
- Agent cytuje źródła bez adresu www (katalog, tekst) odnośnikiem do dokumentu w XBPM zamiast ścieżki `file:` na serwerze.

## 0.11.0 (2026-12-13)
- Konektor katalogu odmawia pracy na katalogu, który dotyka katalogu danych XBPM (także dla źródeł zapisanych wcześniej).

## 0.10.0

- Usunięty konektor REST Confluence i ustawienia `flavor` oraz `include_restricted`. Ustawienia wiedzy są uniwersalne: adres (zwykła strona) albo serwer MCP. Stare wartości w konfiguracji są pomijane przy odczycie.

## 0.9.0

- Ścieżka w drzewie przy pozycji (`trails`, migracja 0066), `GET /api/knowledge-options/users` stronami z szukaniem. Usunięte gotowe szablony kategorii.

## 0.8.0

- Własne kategorie z opisem i wieloma wartościami, liczniki i filtr dokumentów, kategoryzacja w tle po zmianie kategorii, pełne położenie dokumentu.

## 0.7.0
- MCP: samo odświeżanie tylko przy wykrywaniu zmian na serwerze (lista zmian albo wersja elementu), inaczej ręcznie, także zbiorczo.

## 0.6.0
- Bez osobnego rodzaju Confluence: adres z poświadczeniem albo serwerem MCP. Przepis MCP niezależny od systemu, z przeglądaniem i wyborem elementów.

## 0.5.0
- Przeglądanie źródła i wybór pozycji (Confluence: przestrzenie i strony, katalog: foldery i pliki, adres: odnośniki z tego samego serwera). Ostrzeżenie o uciętej liście, limit stron Confluence 1000.

## 0.4.0 (2026-12-07)
- Kategorie dokumentów i sekcji (reguły, potem model), szum pomijany w wyszukiwaniu, filtry w `knowledge_search`, poprawka ręczna.
- Odbiorcy treści z rolami użytkownika, `GET /api/knowledge-options`.

## 0.3.0 (2026-12-07)
- Dostęp przez serwer MCP: przepis na pobieranie układa agent systemowy (model proponuje wywołania, XBPM je wykonuje na wskazanych narzędziach odczytu), na co dzień przepis działa bez modelu. `POST /api/knowledge/{id}/recipe`.

## 0.2.0 (2026-12-07)
- Konektor `confluence` (REST): Cloud i Data Center, linki do stron z podstronami, wersje, pomijanie stron z ograniczeniami (także odziedziczonymi), odnośniki do sekcji.

## 0.1.0 (2026-12-07)
- Indeks źródeł wiedzy: pozycje (linki), dokumenty, sekcje wg nagłówków, fragmenty, FTS5 i wektory łączone rankingiem RRF.
- Konektory `text`, `dir`, `url`. Sprawdzanie zmian co `config.check_minutes` w tle.
- Narzędzia agenta `knowledge_search` i `knowledge_read`, fragment promptu, filtr odbiorców. Migracja `0059`.

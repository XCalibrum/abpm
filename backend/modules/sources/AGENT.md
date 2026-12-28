# A27: sources (indeks źródeł wiedzy)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**Źródło:** nowy.

## provides
Zobacz `manifest.json`. Definicja źródła należy do A10 (`LibraryKnowledge`, `KnowledgeConfig`).

## Zasady
- Rdzeń zna tylko dokumenty. System źródłowy to konektor (`list`, `fetch`) w `SourceIndex.factories`.
- Dokument, którego konektor nie zwraca na liście, znika z indeksu. `SourceError(status="gone"|"restricted")`
  usuwa treść i zostawia pozycję z przyczyną.
- Filtr odbiorców jest w `index.search` i `SourceIndex.document`. Nowa droga do treści musi z nich korzystać.
- Treść ze źródeł to dane niezaufane: wynik narzędzia niesie ostrzeżenie `NOTICE`.
- Pętla `loop()` działa tylko na węźle prowadzącym pracę w tle.

## Pliki (rodzaj `files`)
- Bajty każdej wersji w `knowledge_file_versions` (do 10 wersji), bieżący stan i wyciągnięty tekst w `knowledge_files`. Kaskada ze źródłem.
- Typ tylko po zawartości (`extract.sniff`), limity z `config.max_file_mb` i `config.file_types`. Tekst wyciąga się przy wgraniu, indeks czyta go `FilesConnector` (bez sprawdzania w tle, wgranie zleca synchronizację).
- DOC: tabela fragmentów Worda przez `olefile`. Gdy się nie uda, plik zostaje z uwagą (zapisz jako DOCX lub PDF).
- Zdjęcia: w indeksie nazwa, wymiary i opis od człowieka. Bez OCR. `knowledge_read` oddaje obraz do obejrzenia (`mcp_gateway.RichResult`, do 5 MB, bez BMP).
- Eksport źródła (transfer) nie zabiera plików.

## Powiązania (`relations.py`)
- Przypięte do źródła albo dokumentu. Dokument pamiętany po identyfikatorze u źródła, więc przeżywa ponowne indeksowanie.
- Jedna zasada dostępu (`relations.visible`): odbiorcy źródła i dokumentu, `limited_to`, a po zniknięciu dokumentu tylko właściciel źródła. Każda nowa droga do powiązań idzie przez `find` albo `get`.
- Dodaje osoba z `agent.run`, która widzi źródło. Zmienia i usuwa autor albo edytujący źródło.
- Agent tylko dodaje i szuka (do 50 wpisów na przebieg). Ślad „czytał treść zawężoną” jest w `knowledge_restricted_runs`, a `runtime.lineage` obejmuje rodziców i wcześniejsze tury rozmowy.
- Wektory: `SourceIndex.embed_relations` i `find_relations`. Sam numer albo adres szuka się dosłownie, opis także po znaczeniu (do 5 wpisów pod trafieniami po słowach).
- Eksport źródła (transfer) nie przenosi powiązań.
- Elementy XBPM (`ELEMENT_KINDS`): w bazie jest tylko identyfikator. Nazwę, adres i dostęp liczy przy każdym odczycie port `ELEMENTS` zasadami modułu, z którego element pochodzi. Bez dostępu wpisu nie ma, a właściciel źródła i autor widzą go bez treści i mogą usunąć.
- Przebieg agenta, który dostał nazwę elementu, jest oznaczany jak po treści zawężonej (`relations.restricted`).
- `of_work`: dokumenty przeczytane w przebiegu procesu (z gałęziami i delegacjami) i jego powiązania, tylko widoczne dla pytającego.
- Narzędzia wiedzy zapisują, czego użył przebieg (`knowledge_uses`). Wpisy `origin=system` dopisuje moduł `harvester`; `find`/`get` z `hidden=True` (tylko API dla człowieka) oddają właścicielowi źródła cudzy wpis bez treści.

## Ograniczenia
- Wektory: kosinus w Pythonie po wszystkich fragmentach źródeł agenta. Dobre do kilkunastu tysięcy fragmentów.
- Lista przebiegów z treścią zawężoną (blokada zapisu pamięci) jest w pamięci procesu.
- Rodzaj `repo` nie jest indeksowany.

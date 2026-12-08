# A27: sources (indeks źródeł wiedzy)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · plan: todo/wiedza-indeks.md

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

## Ograniczenia
- Wektory: kosinus w Pythonie po wszystkich fragmentach źródeł agenta. Dobre do kilkunastu tysięcy fragmentów.
- Lista przebiegów z treścią zawężoną (blokada zapisu pamięci) jest w pamięci procesu.
- Rodzaj `repo` nie jest indeksowany.

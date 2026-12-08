# Tabela w procesie: agent przygotowuje listę, człowiek wybiera wiersz

Umowa tekstowa z agentem (jak `PYTANIE:` i `WERDYKT:`): wynik kroku zawiera **jeden blok** `abpm-table`
z tablicą obiektów JSON. Klucze obiektów to klucze kolumn pola „Tabela” (z etykiet: „Klucz” → `klucz`,
„Tytuł” → `tytul`).

````
Znalazłem 2 zadania.
```abpm-table
[{"klucz": "KEY-1", "tytul": "Pierwsze"}, {"klucz": "KEY-2", "tytul": "Drugie"}]
```
````

- Pusta lista `[]` to poprawna, pusta tabela (bramka może wtedy zakończyć proces bez zadań dla człowieka).
- Brak bloku albo błędny JSON przy wymaganym polu → krok z tabelą kończy się błędem (ścieżka błędu).
- Limity: do 500 wierszy i 20 kolumn.
- Pole „Tabela” w zadaniu manualnym/podglądzie: źródło „Z kroku procesu” → „Tabela z wyniku kroku”;
  tryb wyboru: bez / jeden / wiele wierszy. Wiersze serwer bierze z danych zadania — klient wysyła tylko numery.
- Wynik zadania: zaznaczone wiersze jako „kolumna: wartość” **oraz** blok `abpm-table`, więc kolejny krok może go
  wiązać tak samo. Następny ekran może pokazać wybrany wiersz: źródło „Z kroku procesu” → „Pole z zadania”.

## Mało tokenów: skrypt zamiast list w kontekście

Dla dużych list (zgłoszenia Jiry, pliki repozytorium) agent **nie wkleja** danych do rozmowy, tylko pisze skrypt
w swoim katalogu roboczym (narzędzia do plików), uruchamia go i zwraca wyłącznie blok `abpm-table`.
Przykład fragmentu skilla:

```
Gdy trzeba przejrzeć więcej niż ~20 pozycji: napisz skrypt (np. Python) w katalogu roboczym, który pobiera
dane i zapisuje je jako JSON; w odpowiedzi podaj tylko krótkie podsumowanie i blok ```abpm-table z kolumnami
klucz, tytul, status. Nie wklejaj surowych odpowiedzi API do rozmowy.
```

Sprawdzenie na prawdziwym Claude CLI to krok ręczny właściciela (testy używają atrapy wykonawcy).
Jira/GitLab konfiguruje się usługą/MCP (konektor A18 nadal TODO).

## Cykliczne odpytywanie bez zaśmiecania listy przebiegów (do decyzji)

Harmonogram startuje proces co cron; każde puste odpytanie zostawia zakończony przebieg. Opcje:
(a) przebieg „pusty” (koniec na bramce) usuwa się automatycznie po N dniach, (b) lista przebiegów domyślnie
ukrywa puste, (c) bez zmian. Rekomendacja: (b) — nie kasuje historii, a lista pozostaje czytelna.

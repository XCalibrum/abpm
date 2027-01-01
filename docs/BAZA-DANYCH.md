# Baza danych aplikacji

XBPM pracuje na SQLite (plik w katalogu danych) albo na PostgreSQL 13 lub nowszym. Bazę zmienia administrator
w Ustawieniach: System → Baza danych aplikacji → Zmień bazę. Uprawnienie do ustawień bez roli administratora nie wystarcza.

## Przebieg

1. Sprawdzenie celu: połączenie, wersja, kodowanie, prawo do zakładania tabel i to, co już jest w bazie. Login i hasło
   pochodzą z Poświadczeń. Nieistniejącą bazę aplikacja założy sama, jeśli konto ma takie prawo.
2. Tabele: te same migracje co przy starcie. Administrator baz może zrobić to sam skryptem SQL z tego samego ekranu.
3. Praca w tle staje, a trwające przebiegi kończą się (najdłużej 10 minut, potem przenoszenie się poddaje).
4. Stara baza dostaje blokadę zapisu, więc nic w niej nie przybywa. Odczyt działa, zapis zwraca 503 z komunikatem.
5. Kopia w jednej transakcji, porównanie liczby wierszy każdej tabeli i kluczy obcych.
6. Przełączenie bez restartu, także pozostałych węzłów ze wspólnym katalogiem danych (sprawdzają plik co sekundę).

Błąd albo przerwanie do punktu 5 włącznie zostawia aplikację na starej bazie. Stara baza nie jest zmieniana, a powrót
to rodzaj bazy „Poprzednia”. Powrót bez przenoszenia danych pokazuje stan z chwili przełączenia.

## Gdzie jest zapisany wybór

Plik `<katalog danych>/database.json`, adres z hasłem zaszyfrowany kluczem instalacji. Ma pierwszeństwo przed
`ABPM_DATABASE_URL`, dopóki ta zmienna ma wartość z chwili przełączenia. Ręczna zmiana zmiennej albo usunięcie pliku
i restart to droga awaryjna. Po zmianie hasła konta w bazie sprawdź tę samą bazę z nowym poświadczeniem i wybierz „Przełącz”.

## Poza przenoszeniem

- Pliki w katalogu danych (biblioteka, przebiegi, dane dodatków, klucz szyfrowania) zostają na miejscu.
- Bazy PostgreSQL instalator nie kopiuje przy aktualizacji, kopię robi `pg_dump`.
- Agent nie ma narzędzia do zmiany bazy: to decyzja administratora przy ekranie.

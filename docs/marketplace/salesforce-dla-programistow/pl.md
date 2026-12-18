Deweloper Salesforce pracuje na projekcie w formacie źródłowym i steruje organizacją przez Salesforce CLI. Nie dostaje dowolnych poleceń sf: administrator daje mu stałą listę komend z kontrolą każdego parametru, a wdrożenie przyjmuje tylko organizacje testowe.

## Co dostajesz

- sześć komend lokalnych sf: lista organizacji, lista metadanych, pobranie metadanych, walidacja wdrożenia z testami, wdrożenie na organizację testową (alias z przedrostkiem sbx_), testy Apex z pokryciem,
- źródło wiedzy „Projekt Salesforce” (katalog projektu),
- skill z kolejnością pracy i dobrymi praktykami Salesforce (with sharing, USER_MODE, operacje na listach, testy masowe, Permission Set zamiast profili),
- agenta Deweloper Salesforce,
- przewodnik pierwszego uruchomienia.

## Co musisz ustawić

- Salesforce CLI (sf) na serwerze XBPM i logowanie organizacji testowych na koncie, na którym działa API, np. sf org login web --alias sbx_dev,
- katalog projektu w źródle wiedzy i ten sam katalog roboczy w komendach (Ustawienia, System, Komendy lokalne).

## Uwagi

- Import paczki i komendy lokalne wymagają roli administratora. Przed importem podgląd pokazuje pełną linię każdej komendy.
- Agent ma też powłokę do gita w katalogu projektu, dlatego produkcji nie loguj w sf na tym serwerze.

# A36 — translations (języki i tłumaczenia UI)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Administrator zarządza językami interfejsu i poprawia teksty w aplikacji, bez zmiany kodu.

## (c) Jak działa
1. Słowniki PL i EN są w kodzie frontu. Tutaj leżą tylko nadpisania (`locale`, `key`, `value`) i lista języków.
2. Języki pl i en są wbudowane. Można dodać własny (kod, nazwa). Jego teksty biorą się z nadpisań, braki z polskiego.
3. Dwa języki główne (sloty 1 i 2) pokazuje przełącznik w menu. Pozostałe są dostępne z Ustawień.
4. `GET /api/translations` jest publiczne, bo korzysta z niego ekran logowania.

## (d) Granice
- Nie tłumaczy automatycznie i nie przechowuje wartości pól użytkownika w innych językach (etap 8b).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/translations`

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
5. Wartości pól w innych językach (`field_translations`, etap 8b): `GET /fields?ref=`, `POST /fields/resolve` (paczka odnośników dla języka widoku), `PUT /fields/{locale}?ref=` (pusta wartość usuwa) i `POST /fields/translate` (AI, nic nie zapisuje). Odczyt dla zalogowanych, zapis i tłumaczenie z `agent.manage` albo `process.manage`. UI: ikona języków przy polu (`translateRef` w `TextField`, `TextArea`, `RichTextField`), wyświetlanie przez `useLocalized`.

## (d) Granice
- Odnośniki `x.*` należą do dodatków: router pyta o właściciela elementu przez port `Container.addon_field_owner`.
- Wartości pól trzymane są pod odnośnikiem `ref` (np. `agent:<id>:name`), moduł nie wie, do czego należą. Nie czyści ich po usunięciu elementu.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/translations`

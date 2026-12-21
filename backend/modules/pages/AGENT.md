# A23: pages (strony)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · decyzje: [ADR-002](../../../docs/adr/ADR-002-baza-obiektow.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Użytkownik składa stronę (jak Flexi Page) z komponentów pokazujących rekordy obiektów i udostępnia ją konkretnym osobom.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A22, core.

## (c) Jak działa
1. `PageSpec.components`: układ w dół, `size` full albo half. Typy: `table`, `kpi`, `chart`, `record`, `filter`, `markdown`, `clock` (zegar bez obiektu, liczony w przeglądarce), `timeline`.
   Wykres: serie z `series_by`, stos, top N z grupą `__other__`, suma narastająca, grupowanie dat (`date_unit`).
2. Filtr strony ustawia parametr, a filtry komponentów odwołują się do niego wartością `param:<nazwa>`.
3. `component_data` liczy agregacje (liczba, suma, średnia, min, max) na serwerze i zwraca tylko pola wskazane w konfiguracji.
4. Dostęp: autor, `object.manage` albo `PageShare` (użytkownik lub rola). Brak dostępu daje 404.

- Komponent `timeline` (Oś czasu): rekordy z datą początku (i końca) w oknie `window_from`/`window_to`, box z polami `box`,
  kolor według `color_field`. Kliknięcie boxa otwiera `…/records/{rid}` (tylko odczyt, rekord musi spełniać filtr komponentu).
- Komponent `image` (Grafika): zdjęcie z biblioteki, kadr i szerokość, bez obiektu i bez danych z serwera.

## (d) Granice
- Nie zapisuje rekordów (A22). Edycja stron wymaga `object.manage`.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/pages`

## Działania wierszy
`Related.result_field`, `run_field`, `retry_field`, `retry_value`: linki Wyniki i Przebieg oraz przycisk Ponów.

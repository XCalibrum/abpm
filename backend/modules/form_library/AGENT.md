# A29 — form_library (biblioteka formularzy)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Szablon to formularz z danymi. Użytkownik buduje go w „Formularze” albo zapisuje z zadania manualnego i wypełnia nim
kolejne zadania.

## (c) Jak działa
1. Szablon przechowuje tylko pola wypełniane przez człowieka (tekst, liczba, data, tak/nie, wybór) i układ. Wiązania
   z procesem (źródło, AI, krok) są usuwane przy zapisie.
2. Dane mogą być niepełne. Puste i obce klucze odpadają.
3. Wypełnienie zadania: pole o tym samym kluczu i rodzaju. `fits` na liście zostawia tylko szablony, które coś wypełnią.
4. Prywatny widzi autor i administrator, publiczny wszyscy. Zmienia autor i administrator.

## (d) Granice
- Nie zna zadań ani procesów. Tabele, obiekty i rekordy nie trafiają do szablonu.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/form_library`

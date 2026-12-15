# A20 — forms (formularze zadań manualnych)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja — xbpm `editor/formbuilder/model.ts` (rodzaje pól, sekcje),
`human/responses.py` (walidacja odpowiedzi). Zmiany: bez zmiennych API i typów KMD — użytkownik wpisuje tylko
etykiety, klucz pola nadaje się z etykiety i jest stały; bez widoczności warunkowej, tabel i plików.

## (a) Cel
Definicja formularza dla zadania manualnego (A14 `Step.form`) i walidacja odpowiedzi człowieka (A16).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** core.

## (c) Jak działa
1. Formularz = sekcje z polami; rodzaje: tekst, tekst wielolinijkowy, liczba, data, tak/nie, wybór, wielokrotny wybór.
2. `key` pola puste → `Form` nadaje go z etykiety (bez ogonków, unikalny); raz nadany nie zmienia się.
3. `validate_values`: typy, wymagane, opcje; nieznane klucze odrzucane; pole tak/nie nigdy nie jest „brakiem”.
4. `summarize` daje tekst dla następnych kroków procesu.

- Pole `image` (Grafika) tylko wyświetla zdjęcie z biblioteki (`files.images`): `image_id`, `crop` w ułamkach oryginału, `width` w px. Nie ma wartości, więc nie wchodzi do wyników. Kadr nieniszczący, oryginał zostaje.

## (d) Granice
- Nie zna procesu ani zadań (A14, A16); nie przechowuje pól `secret`, plików, widoczności warunkowej.

## (e) Testy
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/forms`

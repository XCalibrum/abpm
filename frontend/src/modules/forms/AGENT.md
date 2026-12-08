# F08 — forms (kreator i wypełnianie formularza zadania manualnego)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** adaptacja — xbpm `editor/formbuilder` (układ palety, płótna i panelu,
przeciąganie z palety, podgląd). Zmiany: bez zmiennych API, typów KMD, widoczności warunkowej, tabel i plików;
formularz to sekcje z polami (tekst, tekst wielolinijkowy, liczba, data, tak/nie, wybór, wielokrotny wybór).

## (a) Cel
Zbudowanie formularza dla zadania manualnego (A14 `Step.form`) i jego wypełnienie przez człowieka (F07).

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** design_system, A20 (ten sam kształt `Form`).

## (c) Jak działa
1. Użytkownik wpisuje tylko etykiety, podpowiedzi i opcje. Klucz pola powstaje z etykiety (`slugify`, jak A20); pola
   dodane w tej sesji dostają klucz z ostatecznej etykiety przy zapisie (`cleanForm(form, savedKeys)`), zapisane
   zachowują stary — zmiana etykiety nie zmienia danych.
2. Kreator: paleta (klik dodaje po zaznaczonym polu, przeciągnięcie wstawia w linię upuszczenia), płótno z sekcjami
   (przeciąganie pól między miejscami i sekcjami, natywne HTML5 DnD), panel zaznaczonego pola/sekcji, podgląd.
3. `problems(form)`: pusta etykieta, wybór bez opcji, powtórzone opcje — blokują zapis w `StepFormBuilderPage`.
4. `FormFill`: wartości jako teksty (liczby i daty waliduje serwer), błędy serwera przy polach po kluczu.

## (d) Granice
- Nie zapisuje (robi to strona kroku w F06) i nie wysyła odpowiedzi (F07 `TaskForm`).

## (e) Testy
- Komenda: `cd frontend && npx vitest run src/modules/forms` (+ sprawdzone w Chromium: przeciąganie z palety i zmiana kolejności).

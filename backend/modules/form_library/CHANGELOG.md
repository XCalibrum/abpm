# form_library — historia zmian

## 0.3.0 — 2026-12-26
- Konflikt zapisu: odpowiedzi mają `revision`, a `PUT …?base=` z nieaktualnej wersji kończy się `409 form_library.stale` (ta sama treść i zapis bez `base` przechodzą, `app/core/revision.py`).

## 0.2.0 (2026-12-14)
- API wymaga uprawnienia `form.use`.

## 0.1.0 (2026-12-14)
- Biblioteka formularzy: szablon to formularz z danymi, foldery, widoczność, dopasowanie do formularza zadania.

# CHANGELOG — A17 artifacts

## 0.3.2 — 2026-12-27
- Kopie z `fork_self` nie zbierają plików ze wspólnego katalogu, robi to rodzic.

## 0.3.1 — 2026-12-26
- `for_runs`: artefakty wielu uruchomień jednym zapytaniem (widok przebiegu bez zapytania na krok).

## 0.3.0 (2026-12-13)
- Lista, pobranie i podgląd plików wyniku sprawdzają dostęp do przebiegu agenta (cudzy = 404).

## 0.2.0 (2026-12-09)
- `GET /api/artifacts/{id}/preview`: obraz z wyniku agenta do wstawienia jako `<img>` (SVG, PNG, JPG, GIF, WebP) z nagłówkami CSP `sandbox` i `nosniff`. Pobieranie zostaje zawsze jako załącznik.

## 0.1.0 — 2026-11-23
- Po każdym uruchomieniu: pliki utworzone/zmienione w katalogu roboczym (bez ukrytych i załączników) i linki z podsumowania.
- Pobieranie jako załącznik, tylko z wnętrza katalogu roboczego uruchomienia.

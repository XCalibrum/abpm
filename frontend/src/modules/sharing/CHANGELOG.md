# CHANGELOG — F23 sharing

## Niewydane
- Lista paczek zgłasza stan czatowi na ekranie (`useAssistantList`).
- Import: przycisk „Wybierz z gotowych paczek” otwiera listę paczek z portalu (każdy rodzaj, wyszukiwanie, alfabet, strony), wybór pobiera plik i przechodzi do zwykłego podglądu importu.
- `AccessSummary` (sekcja „Dostęp do elementów” w szczegółach użytkownika): `KindPicker` w trybie tylko do odczytu, zakładki rodzajów, szukanie, strony i powód dostępu przy elemencie.

## 0.2.0 (2026-12-15)
- Kreator paczki: przy wybranym elemencie ikona „Dołącz komentarze” (domyślnie wyłączona). Szczegóły paczki i podgląd importu pokazują liczbę komentarzy.

## 0.1.0 (2026-12-15)
- Współdzielenie: lista paczek, kreator paczki z zależnościami, import z podglądem i wynikiem, scena skoków ośmiornic.
- Usunięty notatkowy opis formatu paczki („Paczka to plik JSON bez sekretów…”) z listy paczek; import i tak pokazuje braki po stronie docelowej.
- Sekcje (karty) na stronach paczek są zwijane i rozwijane; stan pamiętany w ciasteczku (ten sam mechanizm co karty agenta).

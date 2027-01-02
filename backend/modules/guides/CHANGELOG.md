# guides — historia zmian

## 0.5.1 (2027-01-02)
- Manifest deklaruje zależność od `translations`.

## 0.5.0 (2027-01-01)
- Krok „Prezentuj” ma opcję odsłuchu (`listen`). Tekst kroku czyta dodatek z `router.read_aloud` (Talker): `GET /api/guides/listen` oraz `GET` i `POST /api/guides/{id}/steps/{krok}/listen`.
- Import do systemu bez takiego dodatku pomija odsłuch, wgrywa przewodnik i podaje pominięte kroki (`listen_skipped`).

## 0.4.0 (2026-12-31)
- Krok „Prezentuj” ze wskazanym elementem prowadzi na listę zamiast do szczegółów: filtry listy są chwilowo zawieszone, otwiera się folder i strona z elementem, a element ma obramowanie (do zamknięcia dymka).

## 0.3.0 (2026-12-17)
- Krok „Prezentuj” (`present`): ekran (menu z elementem albo `route`) i tekst z edytora, który pokazuje ośmiornica w dymku. Nie zaznacza się sam, tylko przyciskiem „Rozumiem”. Eksport i import po nazwach.

## 0.2.0 (2026-12-15)
- Krok Zweryfikuj ma opcję `show_comments`: po przejściu do kroku otwiera się kolumna komentarzy elementu. Zapisywana, eksportowana i importowana.

## 0.1.0 (2026-12-15)
- Przewodniki: kroki Utwórz, Zweryfikuj, Rozmawiaj, foldery, widoczność, postęp użytkownika z automatycznym wychwytywaniem, reset, eksport i import.
- Uprawnienie `guide.manage` (autorzy procesów, agentów i skilli), migracja `0080`.
- Narzędzia Budowniczego: `builder_list_guides`, `builder_get_guide`, `builder_create_guide`, `builder_update_guide`.

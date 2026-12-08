# CHANGELOG — A11 chat

## 0.2.0 — 2026-12-08
- Wiadomość może dołączyć rekordy obiektów (`records`) do kontekstu rozmowy.

## 0.1.0 — 2026-11-23
- Rozmowa = jedna sesja Claude CLI i jeden katalog roboczy; wiadomość = uruchomienie A09 (`--session-id`, potem `--resume`, gdy sesja powstała).
- Załączniki (do 20 MB, bezpieczne nazwy, bez nadpisywania) w `attachments/`; z załącznikiem agent dostaje `Read` (ograniczony do katalogu).
- Tytuł z pierwszej wiadomości; blokada drugiej wiadomości, gdy agent odpowiada.

# translations — historia zmian

## 0.3.0 (2026-12-30)
- Teksty elementów dodatków (`x.<dodatek>:<element>:<pole>`) czyta i zapisuje tylko właściciel elementu albo administrator, a `resolve` ich nie oddaje. `forget_fields` usuwa wartości o wspólnym początku odnośnika.

## 0.2.0 — 2026-12-29
- Odnośniki `mail:*` (teksty poczty systemowej) zapisuje tylko `user.manage`; tłumaczyć AI może też zarządzający kontami. Tłumaczenie zachowuje wstawki w nawiasach klamrowych.

## Niewydane
- Wartości pól w innych językach zapisuje też osoba z `object.manage` (edytuje strony).
- Usunięcie agenta, skilla albo procesu zabiera jego wartości pól w innych językach (`cleanup.py`, nasłuch `before_flush`).

## 0.1.0 (2026-12-19)
- Języki UI (polski i angielski wbudowane, własne dodawane w aplikacji), dwa języki główne, nadpisania tekstów per język i klucz. Odczyt bez logowania, zmiany z `settings.manage`.

# CHANGELOG A33 local_commands

## 0.1.1 — 2026-12-26
- Bliźniak (A43): `run` w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.

## 0.2.0 (2026-12-31)
- `GET /api/local-commands/browse` (tylko administrator): foldery i programy z dysku serwera dla pola „Program”.
- Windows: program podany nazwą szukany tylko z rozszerzeniami z PATHEXT. Wcześniej wygrywał plik bez rozszerzenia (np. skrypt `sf` obok `sf.cmd` w Salesforce CLI) i start kończył się błędem „nie jest prawidłową aplikacją Win32”.
- Wartość parametru nie zaczyna się od `@`, a przy wzorcu domyślnym nie zawiera segmentu `..`. Program podany samą nazwą szukany tylko w katalogach PATH ze ścieżką pełną (bez bieżącego katalogu), ścieżka względna odrzucana.

## 0.1.0 (2026-12-17)
- Lista komend lokalnych (migracja `0086`), wykonawca bez powłoki, API `/api/local-commands` (uprawnienie `command.manage` tylko dla administratora), narzędzia MCP `cmd_<id>` dla skilli z wpisem `cmd:<id>`.

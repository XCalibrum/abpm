# addons

## 0.2.1
- `POST /addons/upload?expected=<id>`: aktualizacja z pliku odrzuca paczkę innego dodatku.

## 0.2.0
- Dodatek może dawać zdarzenia usługom wyzwalającym: `Host.triggers`, `save_trigger`, `set_trigger_enabled`, `delete_trigger` i `router.trigger_stream(source)`. `triggers` w `addon.json` pokazuje źródło na ekranie nowej usługi. `API_VERSION` bez zmian, starsze dodatki działają.

## 0.1.0
- XBPM Voice wydzielony do dodatku: nakładki (`Layer`) i `Host.require`.
- Instalacja, usuwanie i ładowanie dodatków bez restartu. Pierwszy dodatek: UDM (Universal Device Manager).

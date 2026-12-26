# A42 — addons (dodatki)

Ogólny host dodatków. Dodatek to osobne repozytorium (np. `XCalibrum/xbpm-udm`, Apache 2.0) wydawane jako ZIP.

- Układ ZIP: `addon.json`, `python/<pakiet>/` (z funkcją `create(host) -> APIRouter`), `web/index.js` (ES module),
  opcjonalnie `requirements.txt` (instalowane do `<dodatek>/site`, nie do środowiska aplikacji).
- `"layer": true` w `addon.json`: interfejs eksportuje `Layer`, pokazywany na każdym ekranie (XBPM Voice).
- Dane dodatku: `<data_dir>/addons-data/<id>` (przetrwają aktualizację i usunięcie).
- Dodatek korzysta tylko z `Host` (`host.py`). Zmiana niezgodna = wyższe `API_VERSION`.
- Instalacja to uruchomienie obcego kodu na serwerze, więc wymaga `server.execute` i jest audytowana.
- UI: `frontend/src/modules/addons`. Testy: `pytest modules/addons`.

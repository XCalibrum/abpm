# A38 — voice (XBPM Voice)

Dyktowanie treści do pól. Model mowy działa na serwerze XBPM, nagranie go nie opuszcza i nie jest zapisywane.

- Model: NVIDIA Parakeet TDT 0.6B v3, licencja CC BY 4.0 (wymaga podania autora: ekran Ustawień i `NOTICE`),
  eksport ONNX int8, biblioteka `onnx-asr` (MIT). Działa na procesorze, 25 języków, w tym polski.
- Instalacja (administrator): `pip install --target <data_dir>/voice/site`, model do `<data_dir>/voice/model`
  (około 800 MB razem z bibliotekami). Bez instalacji aplikacja nie pokazuje mikrofonu.
- Mikrofon w przeglądarce wymaga https albo localhost. Nagłówek `Permissions-Policy` ma `microphone=(self)`.
- UI: `frontend/src/modules/voice`. Testy: `pytest modules/voice` (bez pobierania modelu).

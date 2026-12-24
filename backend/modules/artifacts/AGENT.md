# A17 — artifacts (wyniki uruchomień)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (`kmd` z xbpm jako wzór — dane strukturalne później).

## (a) Cel
Wynik pracy agenta dla człowieka: podsumowanie, pliki i linki po każdym zadaniu.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03 (`new_id`), A09, core.

## (c) Jak działa
1. Podsumowanie = `AgentRun.result_text` (prompt A10 każe kończyć krótkim podsumowaniem).
2. Hak `collector` (wpięty w `app/wiring.py`): pliki z katalogu roboczego zmienione od startu
   uruchomienia (bez `.ukrytych`, `attachments/`, katalogów technicznych; ≤ 200) + linki http(s)
   z podsumowania (bez kropki/przecinka na końcu, bez duplikatów; ≤ 50).
3. Pobranie: ścieżka rozwiązywana i sprawdzana względem katalogu roboczego; zawsze `attachment`.

4. Własną, trwałą kopię plików z artefaktów robi moduł `library` (A37): artefakt zależy od katalogu roboczego
   przebiegu i znika razem z nim, biblioteka nie.

## (d) Granice — czego moduł NIE robi
- Wnioskowanie schematu danych strukturalnych (dojdzie z procesami — wejście kolejnego kroku, A14/A15).

## (e) Kryteria akceptacji i testy
- [x] plik utworzony przez agenta → artefakt do pobrania; ukryte pliki pominięte
- [x] ścieżki poza katalogiem i linki nie do pobrania; ekstrakcja linków
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/artifacts`

## (f) Referencje
- PLAN-REALIZACJI.md: model pojęciowy „Artefakt”, Faza 2 p.11

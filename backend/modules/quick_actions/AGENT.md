# A34: quick_actions (szybkie akcje obiektów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy.

## (a) Cel
Na obiekcie definiuje się szybkie akcje: etykieta, opis, ikona, proces i jego dane wejściowe. Akcje pojawiają się
w menu na widoku rekordu, a kliknięcie od razu uruchamia proces z danymi z tego rekordu.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A14 `processes`, A20 `forms`, A22 `objects`, core.
Router woła `container.engine.start` (A15).

## (c) Jak działa
1. Parametr wejściowy procesu dostaje wartość z pola rekordu (`source=field`), stałą (`value`) albo sam rekord
   (`record`, tylko parametr typu „Rekord” tego obiektu). Parametr „Rekord” innego obiektu wypełnia pole „Odwołanie”.
2. Reguła widoczności to drzewo filtra (`app/core/filter_expr.py`) na polach rekordu, oceniane przez
   `objects.records.matches`, czyli tymi samymi regułami co lista rekordów. Pusta reguła: akcja zawsze widoczna.
3. `problems` sprawdza akcję wobec opublikowanej wersji procesu i obiektu: proces widoczny dla osoby, opublikowany,
   startowany przez człowieka, bez uwag, znane parametry i pola, wymagane parametry wypełnione, stałe poprawne
   (`forms.validate_values`). Zapis z uwagami: 422. Akcja, która później dostała uwagi (zmiana procesu albo pola),
   zostaje zapisana, pokazuje uwagi w konfiguracji i znika z menu rekordu.
4. Uruchomienie powtarza sprawdzenie (409 `quick_actions.unavailable`), potem `engine.start` ze źródłem
   „Szybka akcja: etykieta”. Bez parametru „Ten rekord” rekord jest dołączony do przebiegu (`records`).
5. Usunięcie obiektu usuwa jego akcje (klucz obcy). Usunięty proces zostawia akcję z uwagą.

## (d) Granice
- Nie zapisuje rekordów i nie zna kroków procesu. Uprawnienia: konfiguracja `object.manage`, uruchomienie
  dodatkowo `process.run` (bez niego menu jest puste).
- Akcje nie wchodzą do eksportu obiektu (tak jak widoki list i listy powiązane).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/quick_actions`

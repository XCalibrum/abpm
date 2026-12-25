# A40: proof (wynik z dowodem)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (plan „Wynik z dowodem”, etap 1).

## (a) Cel
Zestawić tekst wyniku agenta z zapisem jego narzędzi i pokazać, co ma pokrycie w źródle, a co nie. Zwykły kod, bez AI.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A09. API używa A03 i A15 (`engine.visibility`).
Logika nie importuje `engine` (tabelę kroków czyta po nazwie), żeby silnik mógł w etapie 2 wołać sprawdzacz bez cyklu.

## (c) Jak działa
1. `atoms.py` wyjmuje z tekstu liczby, daty i identyfikatory. Czyta tak samo wynik i źródła, więc `1 240,50 zł` i `1240.5` to jedna wartość. Zapis dwuznaczny (`1.240`) ma dwa odczyty.
2. `evidence.py` zbiera wartości z wyników narzędzi i z polecenia (dane wejściowe). Wyniki `Write`, `Edit` i podobnych nie są źródłem, bo powtarzają tekst agenta. Zgodność po zaokrągleniu ma znacznik `approx`.
3. `claims.py` czyta ostatni poprawny blok `abpm-proof`. Błędny wpis dostaje wyrok `invalid` i nie psuje pozostałych. Wyroki: `confirmed`, `refuted`, `unknown`, `unchecked` (`absence`, `effect`), `opinion`, `invalid`.
4. `quote`: `t3:items[0].total` albo identyfikator wywołania zamiast `t3`. `t1` to pierwsze wywołanie w przebiegu (kolejność `tool_use`). Ścieżka działa od korzenia odpowiedzi albo od `data`. Bez ścieżki sprawdzane jest wystąpienie w tekście (`rank = text`, słabszy dowód). `input` to dane wejściowe. Liczba w `text` musi zgadzać się z `value`.
5. `calc`: działania na identyfikatorach twierdzeń, `round`, `sum`, `min`, `max`, `abs`, liczone na `Decimal` przez obejście drzewa składni. Składnik niepotwierdzony odbiera potwierdzenie wynikowi. Stała spoza 0, 1, 2 i 100 musi mieć źródło.
6. `scan.py`: `grounded`, `naked` (nie ma w źródłach) albo `unknown`. Ucięty albo zgubiony wynik narzędzia zamienia każde „nie ma” w „nie wiadomo”.
7. Raport procesu pamięta dane niepotwierdzone we wcześniejszym kroku: przepisane z danych wejściowych zostają niepotwierdzone (`inherited`).

## (d) Granice: czego moduł NIE robi
- Nie mówi, że coś jest prawdą, tylko że jest w źródle. Wartość z niewłaściwego wiersza przechodzi, jeśli w źródle istnieje.
- Nie ocenia godzin, adresów URL, znaku liczby w prozie ani liczb do 12 bez jednostki pieniężnej (`too_small`).
- Danych policzonych przez agenta (suma, procent) nie odróżnia od zmyślonych, dopóki nie ma twierdzenia `calc`.
- Nie zna instrukcji agenta, wiedzy ani pamięci, bo nie ma ich w zdarzeniach przebiegu. Dane stamtąd są gołe.
- Raport pojedynczego przebiegu agenta nie wie, że polecenie zawiera wcześniejszy wynik agenta. Wie to raport procesu.
- Sekrety są zamaskowane w zdarzeniach (`***`), więc dane pod takimi polami nie mają pokrycia.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/proof`
- Pomiar: `pytest modules/proof/tests/test_measure.py -s`. Zestawu `fixtures/pomiar.json` nie dobieramy pod wynik.

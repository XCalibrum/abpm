# A40: proof (wynik z dowodem)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**wersja kontraktu:** 0.2.0 · **Źródło:** nowy (plan „Wynik z dowodem”, etapy 1 i 2).

## (a) Cel
Zestawić tekst wyniku agenta z zapisem jego narzędzi i pokazać, co ma pokrycie w źródle, a co nie. Zwykły kod, bez AI.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A09. API używa A03 i A15 (`engine.visibility`).
Logika nie importuje `engine` (tabelę kroków czyta po nazwie), żeby silnik mógł wołać sprawdzacz bez cyklu.

## (c) Jak działa
1. `atoms.py` wyjmuje z tekstu liczby, daty i identyfikatory. Czyta tak samo wynik i źródła, więc `1 240,50 zł` i `1240.5` to jedna wartość. Zapis dwuznaczny (`1.240`) ma dwa odczyty.
2. `evidence.py` zbiera wartości z wyników narzędzi i z polecenia (dane wejściowe). Wyniki `Write`, `Edit`, zapisu pamięci i podobnych nie są źródłem, bo powtarzają tekst agenta. Odpowiedź innego agenta ani pamięć też nie potwierdza (`other_agent`). Zgodność po zaokrągleniu ma znacznik `approx`.
3. `claims.py` czyta ostatni poprawny blok `abpm-proof`. Błędny wpis dostaje wyrok `invalid` i nie psuje pozostałych. Wyroki: `confirmed`, `refuted`, `unknown`, `unchecked` (`absence`, `effect`), `opinion`, `invalid`.
4. `quote`: `t3:items[0].total` albo identyfikator wywołania zamiast `t3`. `t1` to numer nadany przez bramkę MCP i widoczny dla agenta, a w starszych przebiegach kolejność `tool_use`. Narzędzie bez numeru wskazuje się nazwą. Ścieżka działa od korzenia odpowiedzi albo od `data`. Bez ścieżki sprawdzane jest wystąpienie w tekście (`rank = text`, słabszy dowód). `input` to dane wejściowe. Liczba w `text` musi zgadzać się z `value`.
5. `calc`: `from` wskazuje źródła, `expr` liczy na `s1`, `s2` i identyfikatorach innych twierdzeń: `count`, `avg`, daty, `round`, `sum`, `min`, `max`, `abs`, liczone na `Decimal` przez obejście drzewa składni. Składnik niepotwierdzony odbiera potwierdzenie wynikowi. Stała spoza 0, 1, 2, 7, 12, 24, 60, 100 i 1000 musi mieć źródło. Limity: 500 znaków działania, 10 000 wartości, bez `eval`.
6. `scan.py`: `grounded`, `naked` (nie ma w źródłach) albo `unknown`. Ucięty albo zgubiony wynik narzędzia zamienia każde „nie ma” w „nie wiadomo”.
7. Raport procesu pamięta dane niepotwierdzone we wcześniejszym kroku: przepisane z danych wejściowych zostają niepotwierdzone (`inherited`).
8. `rules.py`: zasada w poleceniu i polecenie poprawki. Oba teksty wypadają ze źródeł (`own_prompt`).
9. `gate.py`: wyrok kroku (`confirmed`, `unchecked`, `unproven`) i porównanie poprawki z pierwszym wynikiem (`better`).

## Pomiar (2026-12-26)
Zestaw do strojenia: wykrywalność 91,1 %, fałszywe alarmy 2,1 % (bez dowodu 15,2 %). Zestaw kontrolny, zatwierdzony przed
pierwszym uruchomieniem: wykrywalność 92,1 %, fałszywe alarmy 5,8 % (bez dowodu 29,2 %). Cel „poniżej 5 %” na zestawie kontrolnym
nie jest spełniony, więc wynik jest tylko oznaczany. Poprawka czytania godzin po pomiarze daje tam 3,3 %, ale to już nie jest
niezależna liczba. Bloki dowodu w zestawach pisał człowiek według zasady, więc zgodność prawdziwego modelu jest niezmierzona.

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

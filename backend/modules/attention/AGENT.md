# A39: attention (jedno pytanie)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy (plan „Jedno pytanie”, etap 1)

## (a) Cel
Człowiek rozstrzyga raz wiele otwartych zadań, które pytają o to samo.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A15 (`ProcessRun`: proces, wersja, definicja), A16, core.

## (c) Jak działa
1. Grupa to co najmniej 2 otwarte zadania o tym samym procesie, wersji, kroku, rodzaju, `final`, `allow_reject` i formularzu.
   Liczona na żądanie, bez tabel. Klucz grupy to skrót tych cech.
2. Rodzaje: `approval`, `review`, `ack`. Pojedyncze zostają: `question` (odpowiedź to tekst), `manual` (formularz),
   `repair` i `repair_process` (decyzja o jednej sprawie), `review` wymagający wartości albo wyboru wiersza
   (`human.needs_input`) oraz `ack` z kroku z osobnym zadaniem dla każdej osoby (`assignees.split`).
3. Do grupy wchodzą tylko zadania, które osoba widzi (`human.visible_set`) i może rozstrzygnąć (`human.can_decide`).
4. Podgląd oddaje część wspólną (wiersze treści obecne w każdej sprawie) i różnice (`text`, `varying`: pola o różnych
   wartościach), liczone z całej grupy, a nie ze strony.
5. Odpowiedź przyjmuje jawną listę id (najwyżej `MAX_BATCH`). Każde zadanie jest czytane od nowa i idzie przez
   `human.complete`, własny commit i nasłuchiwaczy (silnik). Zadanie zamknięte, cudze, spoza grupy albo z błędem walidacji
   trafia do `skipped` z powodem. Cudze i nieistniejące wyglądają tak samo.
6. Audyt: `task.complete` przy każdym zadaniu i jeden wpis `task.batch_complete` z listą id.

## (d) Granice
- Bez AI, precedensów i reguł (kolejne etapy planu). Zadania zostają w kolejce Zadań, grupa niczego nie ukrywa.
- Podgląd nie pokazuje danych przebiegu, bo osoba wskazana w zadaniu może nie mieć do niego dostępu.
- Bez narzędzia Budowniczego: agent nie rozstrzyga zadań człowieka, a grupa nie jest elementem konfiguracji.
- Przegląd obejmuje `MAX_SCAN` najstarszych zadań, które mają parę w tym samym kroku.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/attention`

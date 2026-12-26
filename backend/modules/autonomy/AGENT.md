# A48: autonomy (autonomia zarabiana, etap 1)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Sprawdzić na twardych danych, ile akceptacji w procesie da się przewidzieć. System po cichu zapisuje, co zrobi człowiek, zanim
on odpowie, a raport liczy zgodność. Zero wpływu na procesy: niczego nie zatwierdza, nie opóźnia i nie podpowiada.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** A03, A04, A14 (definicja), A15 (`ProcessRun`), A16 (`HumanTask`, hak `CREATED`,
`untouched_values`), A20, A46 (`TaintFinding`), core. **api_requires:** A03.

## (c) Jak działa
1. **Co jest decyzją:** `approval` oraz `review` z możliwością odrzucenia. Wynik: `approve` (bez zmian), `changed` (przyjęte po
   zmianach człowieka, więc bez niego wynik byłby inny) albo `reject`. Pytania, formularze, odhaczenia, podgląd bez odrzucenia,
   zadania naprawy i zadania z próby bliźniaka (`world_id`) nie wchodzą.
2. **Zapis przed decyzją:** `human.create` woła `Observer.note`, które tylko odkłada identyfikator w sesji. Po zatwierdzeniu zadania
   przewidywanie liczy się w tle, w osobnej sesji, a wiersz powstaje w jednej transakcji ze sprawdzeniem, że zadanie jest
   nadal otwarte. Kto zdążył odpowiedzieć wcześniej, nie ma przewidywania. Pętla na węźle prowadzącym nadrabia otwarte zadania.
   Raport pomija wiersz, którego `made_at` nie jest wcześniejsze niż decyzja.
3. **Co wolno wiedzieć:** decyzje tego samego kroku zamknięte przed utworzeniem zadania i cechy z chwili utworzenia (`features.py`):
   liczby, kwoty, tak albo nie, wybory z formularza zadania i parametrów startu, liczba wierszy tabeli, które to pytanie
   w przebiegu, akceptacja po wyczerpaniu poprawek, obca wartość w argumencie sterującym (A46).
4. **Czego nie ma w cechach:** tekstów, dat, osób, grup, rekordów, plików, pól o nazwach sekretów i numerów identyfikacyjnych.
   Pola poufne przychodzą zamaskowane i odpadają. Kto odpowiadał, moduł nie czyta ani nie zapisuje.
5. **Model** (`model.py`): drzewo o najwyżej trzech warunkach, z okrągłymi progami, co najmniej 10 decyzji po obu stronach i istotnym
   zyskiem (test G). Poniżej 5 decyzji nie ma przewidywania. Uczy się z 500 ostatnich decyzji, od 50 co dziesięć nowych.
6. **Wstecz** (`replay`): ta sama funkcja idzie po historii w czasie. Każda sprawa widzi tylko decyzje sprzed jej utworzenia.
7. **Odcięcie historii** (`definition.py`): zmiana treści kroku, kroku, który do niego prowadzi, przejścia między nimi, agenta toru albo
   parametrów startu. Nie odcina nazwa, opis, powiadomienie, przydział ani zmiana dalej w procesie. Powrót do starej
   definicji przywraca jej historię.
8. **Decyzja zbiorcza** (`task.batch_complete` z A39) to jedna decyzja: waży tyle w nauce i w raporcie, trafiona jest tylko w całości.
9. **Raport** (`report.py`): zgodność, dolna granica Cloppera i Pearsona (jednostronna 95 %) i „zawsze najczęstsza decyzja”. Rodzaj decyzji to
   krok, przedział cech i przewidywana decyzja. Jest przewidywalny, gdy dolna granica sięga progu (90, 95, 99 %). Poniżej 30
   decyzji nie ma procentu. Mniej niż 20 % przewidywalnych to warunek porzucenia z planu, ale tylko gdy decyzje bez dość danych
   nie mogłyby tego zmienić.
10. **Krok obowiązkowy dla człowieka:** definicja procesu nie ma takiego pola, więc znacznik stawia się w raporcie
    (`autonomy_required_steps`). Krok jest liczony osobno. Etap 2 nie może go nigdy zdjąć z człowieka.

## (d) Granice
- **Pojedynczego przewidywania nie wolno pokazać** w API zadań, w Budowniczym ani w raporcie. Raport liczy tylko zadania zamknięte.
- Zgodność z człowiekiem nie jest dowodem, że decyzja była dobra. Błędów odkrytych później moduł nie zna.
- Wyroku `proof` (A40) nie ma w cechach, bo nie jest zapisywany, a liczenie go od nowa dla setek przebiegów jest drogie.
- Zmiana wersji agenta albo modelu nie odcina historii (odcina ją zmiana agenta w torze). To robota etapu 3.
- Przewidywalne rodzaje są wybierane na tych samych danych, na których są mierzone, więc przy wielu rodzajach część przejdzie
  próg przypadkiem. Etap 2 musi zostawić kontrolę losową.
- Zadania zadane w trakcie rozstrzygania zbiorczego znają na bieżąco jego sprawy jako osobne, bo wpis powstaje na końcu.
- Raport wstecz obejmuje 2000 ostatnich decyzji kroku.

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/autonomy`

## (f) Referencje
- `todo/przyszlosc/11-autonomia-PLAN.md`, etap 1

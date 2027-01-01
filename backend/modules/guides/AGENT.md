# A31 — guides (przewodniki)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Przewodnik to lista kroków do wykonania w aplikacji i jednocześnie wskazówka dla AI, z czego korzystamy. Autor
(`guide.manage`) układa kroki, każdy użytkownik wykonuje widoczne dla siebie przewodniki, a UI pokazuje kroki w trzeciej
kolumnie.

## (c) Jak działa
1. Krok `create`: pozycja menu (`menu`) i opis, co utworzyć. Krok `verify`: pozycja menu, element (`item_id`, foldery
   obsługuje wybór w oknie) i opis, co sprawdzić. Krok `talk`: agent i gotowe pytanie (`prompt`) z fragmentami `[do uzupełnienia]`. Krok `present` (Prezentuj): ekran (pozycja menu z opcjonalnym elementem albo `route`, np. `/settings`; z elementem otwiera się lista bez zapamiętanych filtrów, a element jest podświetlony, `frontend/src/shared/spotlight.ts`) i obowiązkowy tekst HTML dla dymka ośmiornicy, bez automatycznego zaznaczania.
   Odsłuch (`listen` w kroku `present`): przełącznik jest tylko z dodatkiem z `router.read_aloud` (`READ_ALOUD`, ustawia `addons`). Serwer czyta zapisany tytuł i treść kroku w języku użytkownika, a bez tłumaczenia oryginał (język rozpoznany po treści). Ikona znika, gdy serwer mowy nie odpowiada. Import bez takiego dodatku pomija `listen` i mówi o tym.
2. Pozycje menu to rejestr w `targets.py` (model, ekran listy, ekran elementu). Nowa pozycja = nowy wpis.
3. Postęp jest per użytkownik (`GuideProgress`), brak wiersza = do wykonania. Kroki zaznaczają się same: `create` to nowy
   rekord twórcy, `verify` to edycja wskazanego elementu przez użytkownika (`updated_by`), `talk` to rozmowa z agentem,
   wszystko po `started_at`. Krok można też oznaczyć ręcznie. Reset kasuje postęp.
4. Eksport (`abpm.guide/1`) niesie nazwy elementów, import szuka ich po nazwie wśród widocznych i zwraca `unresolved`.
5. Prywatny widzi autor i administrator, publiczny wszyscy. Zmienia autor i administrator.

## (d) Granice
- Nie wykonuje kroków za użytkownika. Nie sprawdza uprawnień do ekranów docelowych (robi to serwer przy otwarciu).

## (e) Testy
- `cd backend && .venv/Scripts/python -m pytest modules/guides modules/builder/tests/test_builder_guide.py`

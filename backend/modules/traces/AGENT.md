# A44 — traces (ślady odczytów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.1.0 · **Źródło:** nowy

## (a) Cel
Agenci jednego właściciela nie pytają usługi dwa razy o to samo. Drugi dostaje wcześniejszy wynik ze znacznikiem czasu,
a przy pytaniu równoległym czeka na ten sam wynik.

## (b) Kontrakt
- **provides:** `Traces` (port `services.TraceStore`), `purge_loop`, `purge_expired`, `counters`, encje,
  GET `/api/services/{id}/traces`.
- **requires:** A03, A07 (port), A09 (`AgentRun`: właściciel przebiegu), core. **api_requires:** A03.

## (c) Jak działa
1. Domyślnie wyłączone. Włącza je `OperationDef.fresh_seconds` (do 3600) operacji `read_only`. Bez niego agent idzie dawną
   drogą (`ServiceGateway.call`).
2. Klucz śladu to skrót: właściciel przebiegu, usługa, operacja, argumenty, definicja z `updated_at` usługi, poświadczenie i jego
   wersja. Każda zmiana daje inny klucz, także zmiana i powrót do poprzedniej definicji.
3. Wiersz bez treści to odczyt „w toku”, z treścią „widziane”. Wiersz powstaje przed pytaniem do usługi i jest prawem do
   zostawienia śladu. Unikalny klucz rozstrzyga, kto pyta, także między węzłami.
4. Zapis w usłudze (`call` dowolnego wołającego) przed wysłaniem wstawia `trace_writes` i usuwa wszystkie wiersze usługi, a po
   zakończeniu usuwa je drugi raz. Odczyt sprzed zapisu nie ma już wiersza do uzupełnienia, więc nie zostawi śladu. Dopóki trwa
   zapis, odczyty idą do usługi bez śladu. Po wyniku niepewnym (brak odpowiedzi, 5xx, 202) blokada trwa jeszcze 120 s.
5. Czekanie: do limitu czasu usługi, najwyżej 30 s, potem agent pyta sam. Po każdej przerwie usługa, operacja i poświadczenie są
   sprawdzane od nowa. Wiersz po padzie węzła wygasa po limicie czasu usługi i 15 s.
6. Śladu nie zostawiają: błąd, MOCK, broker, plik, tekst ucięty, wynik ponad 64 KB. Najwyżej 200 wyników jednej usługi.
7. Treść leży w bazie, bo węzły API ją dzielą. Jest po redakcji i zaszyfrowana kluczem instalacji. Usuwa ją zapis, usunięcie
   przebiegu lub usługi oraz pętla co 60 s po czasie ważności. Wiek liczy się od zadania pytania.
8. Trafienie: pole `trace` w wyniku narzędzia (zdarzenie `tool_result` przebiegu), audyt `service.trace_hit`, licznik operacji.
9. Błąd magazynu śladów trafia do logu, a odczyt idzie do usługi.

## (d) Granice — czego moduł NIE robi
- Nie dzieli wyników między właścicielami i nie obejmuje kroku „Wywołaj usługę”, ekranu usługi ani Budowniczego.
- Nie widzi zapisów poza XBPM ani przez inną usługę XBPM wskazującą ten sam system. Chroni przed nimi tylko czas ważności.
- Nie obejmuje zewnętrznych serwerów MCP. Ślepe zaułki, obietnice i uczenie czasu to kolejne etapy.

## (e) Kryteria akceptacji i testy
- [x] trafienie, `fresh`, czekanie między węzłami, pad i przerwanie pierwszego agenta
- [x] zerowanie po zapisie (także nieudanym i niepewnym), wyścig odczytu z zapisem, zmiana definicji i poświadczenia
- [x] wyniki bez śladu, szyfrowanie, wygasanie, limit liczby
- [x] inny właściciel, inne poświadczenie, odebrane uprawnienie (`tests/test_security_access.py`)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/traces tests/test_security_access.py`

## (f) Referencje
- `todo/przyszlosc/04-feromony-PLAN.md`, etap 1

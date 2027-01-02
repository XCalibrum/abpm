# CHANGELOG — live

## 0.24.0 (2027-01-02)
- Układ bitwy ze zdjęciami działa we wszystkich motywach.

## 0.23.0 (2027-01-02)
- Tryb fotorealistyczny ma nowy układ bitwy: agent po lewej, zadania na torze (w toku, kolejka, złapane, nieudane), w Zatoce osobna karta na agenta.

## 0.22.0 (2027-01-02)
- Zatoka i scena w czacie w trybie fotorealistycznym rysują zdjęcie morza, ryby i pingwiny.

## 0.21.1 (2027-01-01)
- Święta: Mikołaj w saniach ma oczy i usta.

## 0.21.0 (2027-01-01)
- Styl „Święta”: Mikołaj, renifer, bałwan, piernikowy ludzik, elf i choinka dobierane po kolorze agenta, prezenty jako zadania, śnieżki, sanie z reniferami, choinka i padający śnieg.

## 0.20.0 (2027-01-01)
- Style „Koty” (salon, myszy, kłębki włóczki) i „Psy” (podwórko, kości, piłki). Sześć różnych kotów i sześć różnych psów dobieranych po kolorze agenta.

## 0.19.0 (2026-12-31)
- Style „Wulkan” (dinozaury, meteoryty), „Kosmos” (rakiety, asteroidy, UFO), „Podziemia” (krasnoludy, ogniste potwory) i „Kraina elfów” (łuki, leśne zbiory). Dinozaury (cztery gatunki) i elfy (łuczniczka, zbieraczka, zwiadowca, zielarz) i krasnoludy (sześciu: grubas, chudzielec, siwobrody i inni) mają odmiany dobierane po kolorze agenta. Style z postacią rysuje rejestr `scene/worlds.ts`.

## 0.18.0 (2026-12-31)
- Styl „Egipt” (`egypt`): wielbłądy na kamiennych blokach, zadania jako skarabeusze, kule piasku, pustynia z piramidami i Sfinksem (`scene/desert.ts`).

## 0.17.0 (2026-12-30)
- Styl „Pingwiny”: to pingwin atakuje. Rzuca śnieżkami, przy udanym zadaniu skacze na rybę i ją zjada, przy błędzie ryba ucieka. Pingwin nie przegrywa.

## 0.16.0 (2026-12-30)
- Styl „morze” jak „Pingwiny”: płaskie nocne morze z łódkami zamiast ołówka (`scene/calm.ts`), kreskówkowe ośmiornice w przygaszonych kolorach.

## 0.15.0 (2026-12-30)
- Styl „Pingwiny” w Zatoce i scenie czatu: pingwiny na krach, zadania jako ryby, śnieżki (`scene/ice.ts`).

## 0.14.1 — 2026-12-27
- Zatoka pobiera agentów stronami, więc cechy ośmiornic mają też agenci spoza pierwszych 200.

## Niewydane
- Styl „drony” (Ustawienia, System): agent to wieża obronna, zadanie to dron, mowa i narzędzia to ogień z wieży, sukces to zestrzelenie (`scene/drones.ts`, `shared/drones.tsx`).
- Styl „neuro” (Ustawienia, System): Zatoka i scena w czacie rysują ciemną siatkę, ośmiornice i statki z połączonych węzłów, świetliste pociski (`scene/neuro.ts`, `shared/NeuralOctopus.tsx`).

## 0.13.0 — 2026-12-14
- Kula czekająca na wynik narzędzia nie wisi już w miejscu z żółtą poświatą, tylko krąży wokół ośmiornicy po własnej orbicie. Przy dużym ruchu widać rój kul.

## 0.12.0 — 2026-12-14
- Żywa woda w Zatoce: toczące się fale z pianą, statki i ośmiornice kołyszą się na nich, woda przelewa się przez dół ośmiornic. Ośmiornice co kilka sekund (w walce częściej) walą mackami, od czego idą kręgi bujające pobliskie statki. Kręgi powstają też przy tonięciu i pudle. Wyłączone efekty albo ograniczony ruch zostawiają spokojne morze.

## 0.11.0 — 2026-12-14
- Ośmiornice w Zatoce i w czacie to ta sama realistyczna ośmiornica, co na ekranie logowania (w odcieniu koloru agenta, z dodatkiem i oczami wykonawcy). Bez korony, nutki i ikon na mackach.
- Statki płyną przed i za ośmiornicami (druga warstwa canvas), maleją w stronę horyzontu i nigdy nie są rysowane po niebie (odległe bitwy, kolejka i rzut asystenta są na wodzie).
- Stanowiska ośmiornic pomieszane zamiast równych rzędów.
- Liczniki (agenci, statki, kolejka, w oddali, kto czeka) w prawym górnym rogu sceny zamiast napisów na morzu.
- Gdy agent kończy ostatnie zadanie (sukces, błąd, limit czasu), walkę przegrywa ośmiornica: dostaje salwę, obrywa i tonie, a statek odpływa. Przy kolejnych trwających zadaniach po staremu przegrywa statek.

## 0.10.0 — 2026-12-14
- Przycisk „Sztuczna bitwa” w Zatoce: zmyślone uruchomienia pokazują wszystkie efekty (salwy, armaty, trafienia i pudła, zatapianie, pożary, odpływające statki, szalupy, rzut asystenta, kolejka i bitwy w oddali). Przycisk „Zakończ bitwę” wraca do prawdziwych danych.

## 0.9.0 — 2026-12-13
- Zatoka i scena w czacie w tym samym realistycznym wyglądzie co ekran logowania (`shared/ocean.ts`): niebo ze słońcem i chmurami, morze z falami, odblaskiem i cieniami ryb, szkunery w kolorze agenta (pas na kadłubie, proporczyk) z kilwaterem. Myślenie agenta to latarnia na maszcie zamiast napiętych łuków.

## 0.8.0 — 2026-12-08
- Poprawka: po przełączeniu rozmowy scena w czacie pokazuje trwającą pracę. Statek nie wystaje poza niską scenę. Wybór sceny w czacie osobno dla konta.

## 0.7.0 — 2026-12-02
- Ośmiornice w Zatoce i w czacie mają wygląd ustawiony dla wykonawcy agenta (`AgentTraits.accessory`, `eyes`).

## 0.6.0 — 2026-11-28
- Nowa faza statku `toss` dla asystenta tekstu: ośmiornica łapie łódkę i wyrzuca ją łukiem za horyzont (z obrotem). Przy `prefers-reduced-motion` łódka znika bez animacji.

## 0.5.0 — 2026-11-26
- Jeden strumień na przeglądarkę (`shared/live.ts`): karty z widokiem na żywo czekają w kolejce do zamka `navigator.locks`, lider trzyma połączenie i rozsyła ramki przez `BroadcastChannel`, karta otwarta później dostaje bieżący stan od lidera. Zamknięcie karty lidera przekazuje połączenie następnej bez komunikatu. Liczba kart nie ma już znaczenia dla limitu strumieni ani dla 6 połączeń HTTP/1.1. Bez tych interfejsów każda karta łączy się sama, jak dotąd.
- Ramka `replaced` bez czerwonego komunikatu: ukryta karta łączy się dopiero po powrocie (lider pyta też pozostałe karty), widoczna po 10 s. Usunięte komunikaty „Za dużo otwartych kart” i „przejęła nowsza karta”.
- Strażnik ciszy: 45 s bez żadnej ramki (serwer pinguje co 15 s) zrywa martwe połączenie i łączy od nowa. Proxy Vite i proxy klastra (`scripts/proxy.mjs`) zrywają połączenie przeglądarki, gdy węzeł API przerwie odpowiedź (wcześniej karta wisiała na martwym strumieniu ze stanem „Na żywo”).


## 0.4.0 — 2026-11-26
- Klient strumienia (`shared/live.ts`): przy restarcie API (brak odpowiedzi, 502/503/504) trzy pierwsze próby bez komunikatu o błędzie, potem „API się restartuje, łączę ponownie.”. Ramka `replaced` kończy połączenie bez ponowień (powrót do karty albo „Połącz ponownie”). 429 ma własny komunikat.
- Karta ukryta dłużej niż 30 s zwalnia strumień (przeglądarka ma tylko 6 połączeń HTTP/1.1 na serwer, siódma karta się nie ładowała), po powrocie łączy się z migawką. Podmiana modułu w trybie deweloperskim zamyka stare połączenie.

## 0.3.0 — 2026-11-26
- Zatoka jako widok Kolejki zadań (`/queue?view=live`), przyczyna braku połączenia, numer próby, „Połącz ponownie”.

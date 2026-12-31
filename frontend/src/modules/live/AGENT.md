# F20 — live (Zatoka, żywa mapa pracy agentów)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../../docs/AGENT-COMMON.md) · status: PROGRESS.md · plan: todo/osmiornica.md

**wersja kontraktu:** 0.14.0 · **Źródło:** nowy.

## (a) Cel
Widok „Zatoka” w Dzienniku na żywo (`/log?view=sea`, dawne adresy `/live` i `/queue` przekierowują, `LiveBoard` bez ramy ekranu),
który można zostawić otwarty: ośmiornica to agent, statek to uruchomienie,
strzały to wypowiedzi agenta, kule to wywołania narzędzi, macka zatapia statek po sukcesie (a po ostatnim zadaniu agenta
tonie ośmiornica). Ośmiornica to `LoginOctopus` z ekranu logowania (`SeaOctopus.tsx`). Morze i łódki
rysuje `scene/calm.ts`, w przygaszonych kolorach z `shared/calm.ts`.
Scena pokazuje prawdziwe zdarzenia ze strumienia (nie symulację). Nadmiar ponad limity pierwszego planu
(12 ośmiornic, 80 statków) widać jako odległe bitwy na horyzoncie z liczbami.

## (b) Kontrakt
**provides:** zob. `manifest.json`. **requires:** design_system, agents (`Octopus`), `shared/live.ts`, A09 (`/api/live/*`).

## (c) Jak działa
1. `shared/live.ts`: jedno połączenie SSE na przeglądarkę. Karty z widokiem na żywo czekają na zamek `navigator.locks`
   (`abpm-live-leader`), lider trzyma połączenie i rozsyła ramki przez `BroadcastChannel` (`abpm-live`), nowa karta
   dostaje od lidera migawkę z jego stanu, a przycisk „Połącz ponownie” w innej karcie idzie do lidera. Bez tych
   interfejsów połączenie ma każda karta (ukryta zwalnia je po 30 s). 45 s ciszy (bez pingu) = martwe połączenie.
   Ramka `replaced` bez komunikatu: ukryta karta łączy się po powrocie, widoczna po 10 s.
   Reconnect 1/2/5/10 s z nową migawką, stan po `run_id`.
   Stan ma przyczynę braku połączenia (`error`: `auth.required`, `network`, `http <kod>`) i numer próby (`attempt`).
   401 `auth.required` wysyła `UNAUTHORIZED_EVENT` (powrót do logowania) i kończy ponawianie. `reconnect()` łączy od razu,
   tak samo zdarzenia `online` i `visibilitychange`. Pasek liczników pokazuje przyczynę i przycisk „Połącz ponownie”.
   Nasłuch nie woła modelu, serwer tylko czyta bazę (co 2 s, przy pustej sali co 30 s).
2. `scene/model.ts`: czysty silnik (bez Reacta). `apply(migawka|zdarzenie)`, `step(dt)` ze stałym krokiem.
   Reguły: `queued` = statek na kotwicowisku, `started` = rejs do ośmiornicy w osobnym torze, `thinking` = latarnia na maszcie,
   `speak` = salwa strzał (1 do 5), `tool_use` = wystrzał kuli (do czasu wyniku krąży po własnej orbicie, `orbit` w `scene/draw.ts`), `tool_result` ok = trafienie z pluskiem w kolorze agenta,
   błąd = pudło i czerwony plusk, `delegated` = szalupa, `finished`: sukces = macka i zatopienie, błąd/limit = płonie i tonie,
   przerwanie = odpływa. Koniec ostatniego zadania agenta (poza przerwaniem, asystentem tekstu, czatem i ograniczonym ruchem)
   = ośmiornica przegrywa i tonie (`Octo.dying`), statek odpływa. Ośmiornica bez aktywności znika po 60 s.
3. Horyzont: agenci ponad 12 to miniatury z plakietką „×N”, błyski z natężenia `tool_use`, liczniki zbiorcze po bokach.
   Awans na pierwszy plan przy wzroście aktywności albo po kliknięciu (zamiana miejscami z najmniej aktywną).
4. `scene/draw.ts` rysuje dwie warstwy canvas (pod i nad ośmiornicami, `inFront` wybiera statki), `SeaScene.tsx` składa je
   z ośmiornicami DOM i licznikiem w rogu. Woda (fale, kręgi od macek, kołysanie statków) to `scene/water.ts`,
   wyłączana razem z efektami. Karta ukryta = pętla stoi,
   po powrocie scena uzgadnia się z migawką. `prefers-reduced-motion`: statyczne ikony, bez pocisków.
5. `?demo=1` (opcje `agents`, `ships`, `slots`): generator zdarzeń zamiast serwera, ten sam kod sceny i liczników. Włącza go też przycisk „Sztuczna bitwa” na pasku liczników (efekty zawsze włączone, klik w statek i ośmiornicę nie otwiera podwidoku).
6. Układ pionowo: scena, pasek liczników (połączenie, sloty, kolejka, ostatnia godzina), zwijany dziennik i lista „W oddali”.
   Klik w statek lub ośmiornicę otwiera podwidok z linkiem do `/runs/:id` albo `/agents/:id`.

7. Style z postacią (`penguins`, `egypt`, `volcano`, `space`, `dungeon`, `elves`) są w rejestrach `shared/worlds/index.tsx` i `scene/worlds.ts`; rysunki czterech ostatnich to dane w `shared/worlds/mascots.ts`, kopiowane do xbpm-desktop i xbpm-mobile. Styl graficzny (`ui.look`): `sea`, `neuro`, `drones` albo `penguins` (pingwiny na krach, zadania jako ryby, rysunek `scene/ice.ts`, tylko zwierzęta, bez ludzi i małp). W `drones` silnik jest ten sam, ale pociski lecą z wieży do drona i go śledzą (`Projectile.homing`), drony wiszą nad wieżą, a lufa celuje w `Octo.aim`. Rysunek: `scene/drones.ts` (canvas) i `shared/drones.tsx` (wieża, mały dron, tło logowania).

## (d) Granice
- Strumień niesie tylko metadane. Moduł nigdy nie pokazuje treści promptów ani wyników.
- Bez dźwięków, replayu historii i osobnych statków dla kroków procesu (plan: „poza zakresem”).

## (e) Kryteria akceptacji i testy
- [x] silnik sceny na sekwencjach zdarzeń (limity, znikanie, 20 i 40 agentów, awans, liczniki zgodne z migawką)
- [x] klient strumienia: migawka + zdarzenia, reconnect bez duplikatów, `bye`, odpytywanie przy 429
- [x] `LivePage`: liczniki z migawki, dziennik bez treści, przyczyna braku połączenia i ponowienie
- [x] przeglądarka (Playwright): kolejka, salwy, armaty, zatopienie, 375 px bez przewijania poziomego, 57 fps przy 40 agentach i 150 statkach, prawdziwy przebieg widoczny na żywo
- Komenda: `cd frontend && npx vitest run src/modules/live src/shared`

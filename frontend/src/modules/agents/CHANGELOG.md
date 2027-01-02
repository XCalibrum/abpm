# CHANGELOG — F04 agents

## 0.33.0 (2027-01-02)
- Lista agentów w trybie fotorealistycznym pokazuje zdjęcia postaci także w motywie morskim.

## 0.32.0 (2027-01-02)
- Maskotka i ryby na liście agentów mają wersję fotorealistyczną.

## 0.31.3 (2026-12-31)
- Skill: komendy lokalne to osobna podsekcja w sekcji XBPM, obok „Wbudowane”.
- Skill: wiedzę wybiera się w oknie z szukaniem i folderami, jak serwery MCP.

## 0.31.2 (2026-12-31)
- Wiedza: „Podstawowe informacje” i „Konfiguracja” to osobne karty, bez wspólnej nadrzędnej.

## 0.31.1 (2026-12-31)
- Pierwsza sekcja widoku skilla ma tytuł „Podstawowe informacje” i się zwija, jak w innych widokach.

## 0.31.0 (2026-12-30)
- Styl „morze”: ośmiornica agenta płaska, w przygaszonym kolorze agenta, bez filtra ołówka (`shared/calm.ts`).

## 0.30.0 (2026-12-30)
- Styl „Pingwiny”: pingwin pokazuje konfigurację agenta (plakietki, model, pamięć, zadania jako ryby).

## 0.29.1 (2026-12-29)
- Filtry listy agentów opisane dla czatu na ekranie.

## 0.29.0 (2026-12-29)
- Grupa narzędzi „Sterowanie widokiem” w skillu.

## 0.28.0 — 2026-12-27
- Wybór sub-agentów szuka i stronicuje na serwerze (wcześniej tylko pierwsze 200 agentów).

## 0.27.0 — 2026-12-26
- Strona agenta, skilla i wiedzy: wybór przy konflikcie zapisu, znacznik „X edytuje” i odświeżanie po cudzej zmianie. Niezapisany tekst zostaje.

## 0.24.0 — 2026-12-26
- Lista agentów stronicowana na serwerze, filtry: model, wysiłek, skill (okno z szukaniem), sub-agenci. Dodatkowe kolumny tabeli.
## 0.26.0 — 2026-12-26
- Znacznik „X edytuje” na stronie agenta.

## 0.25.0 — 2026-12-22
- „Kiedy zlecać” przy sub-agencie to edytor WYSIWYG z przełącznikiem na tekst (limit wskazówki 2000 znaków). Asystent AI pola ma przycisk „Zaproponuj na podstawie ustawień sub-agenta”: AI dostaje rolę, opis, cel, skille i zasady sub-agenta (`POST /forms/assist-text` z polem `context`).

## 0.24.0 — 2026-12-20
- Dodatek wykonawcy zawsze widoczny, także w motywie sezonowym i w każdym stylu (rysunek, Zatoka, neuro): leży na wierzchu dodatku sezonowego, czapka w Wigilię dostaje białe futerko i pompon zamiast czapki Mikołaja, a kurczaczek siada obok niej. Czapka i muszka są większe, okulary w stylu neuro mają kolor tekstu motywu (widać je na jasnym tle). Ośmiornice Zatoki w stylu morskim noszą też dodatek sezonowy (`WornAccessory`).

## 0.23.0 — 2026-12-08
- Opis agenta w edytorze WYSIWYG i z formatowaniem w podsumowaniu.

## 0.22.0 — 2026-12-08
- Dostawca modelu, model i wysiłek w jednej kolumnie, opis na całą szerokość. Wysiłek także dla API zgodnego z OpenAI.

## 0.21.0 — 2026-12-08
- Szczegóły agenta: karta „Informacje” (pola audytu z A10 0.15.0), a administrator widzi w niej także ścieżki katalogów agenta (`GET /api/agents/{id}/dirs` z A09 0.19.0): stały katalog agenta i katalog roboczy ostatniego przebiegu.

## 0.20.0

- Rodzaju zapisanego źródła wiedzy nie da się zmienić. Rodzaj i sposób dostępu widać w szczegółach i na liście.

## 0.19.0

- Wiedza: rodzaj Confluence usunięty z listy, jego ustawienia należą do adresu.

## 0.18.0

- Wiedza: rodzaj Confluence, ustawienia indeksu i panel indeksu pod formularzem (moduł `sources`).

## 0.19.0 — 2026-12-02
- Wygląd ośmiornicy zależy od wykonawcy (CLI): dodatek (okulary, czapka, słuchawki, muszka) i oczy (śpiące, gwiazdki). `Octopus` przyjmuje `accessory` i `eyes`, `octopusLook.ts` czyta wygląd z ustawień (`useOctopusLooks`). Lista agentów zwraca `runtime`.

## 0.18.0 — 2026-12-02
- „Dane z XBPM” ustawia się w skillu (karta w formularzu skilla), agent jej nie ma. Karty „Wiedza” i „Narzędzia” agenta pokazują tylko to, co agent ma ze skilli, bez podpowiedzi „dodaj skill” (puste sekcje i karty znikają).
- Sub-agenci: zawsze przycisk „Dodaj…” z podwidokiem wyboru, plus w nagłówku karty tworzy nowego agenta.
- Dziedzice: sekcja „Dziedzice” na dole strony agenta z plusem (utwórz dziedzica) i odpinaniem bezpośrednich dzieci. Przycisku „Utwórz dziedzica” na górze już nie ma. `RelatedList` przyjmuje `actions` i `empty`.

## 0.17.0 — 2026-12-01
- Narzędzia wbudowane i Budowanie w XBPM wybiera się w skillu (karty „Wbudowane” i „Budowanie w XBPM” w formularzu skilla, zakres bez uprawnienia zablokowany). Karta „Narzędzia” agenta pokazuje je tylko do odczytu z dopiskiem „ze skilla: …” albo podpowiedzią, gdy ich brak.

## 0.16.0 — 2026-11-28
- Karta „Dane z XBPM”: przełącznik i wybór obiektów (wszystkie albo wybrane).

## 0.15.0 — 2026-11-28
- Karta „Sub-agenci” (D3): do 8 dostępnych agentów przełączniki w bloku, więcej: przycisk „Wybierz agentów” otwiera podwidok z breadcrumbem, szukaniem po nazwie, roli i modelu i zaznaczaniem. Licznik „Wybrano n z 10”, po osiągnięciu limitu pozostali agenci są wyłączeni. Agent nie widzi siebie na liście. Wybrani zostają w bloku ze wskazówkami.

## 0.14.3 — 2026-11-28
- Asystent AI w opisie agenta oraz w treści i wzorze wyniku skilla.

## 0.14.2 — 2026-11-28
- Formularz agenta `openai-compatible`: etykieta „API zgodne z OpenAI” bez wzmianki o OpenHands i bez uwagi o izolacji (zostaje w karcie Ustawień). Grupa „Wbudowane” pokazuje tylko pliki i polecenia systemowe, bez Internetu. Skill: etykiety „Potrzebne narzędzia” i „Serwery MCP” bez dopisku.

## 0.14.1 — 2026-11-26
- Skill: sekcja „Jak ma działać” (wcześniej „Jak to robić”) zwijana, rozwinięta dla nowego skilla, zwinięta przy edycji z pierwszą linią jako podglądem.

## 0.14.0 - 2026-11-25
- Karta „Budowanie w XBPM”: przy wszystkich zakresach podpowiedź o trybie przewodnika (bez osobnego przycisku, tryb włącza się pełnym zestawem zakresów).

## 0.13.0 - 2026-11-25
- Karta „Sub-agenci” (wybór agentów z katalogu i wskazówka „kiedy zlecać”), ikonka „Sub-agent: …” na kafelku agenta używanego przez innych, małe ośmiorniczki sub-agentów obok dużej (`SubAgentFleet`: spokojna albo pracująca, dziedzice mniejsi, najwyżej 3 poziomy i licznik „+N”).

## 0.12.0 — 2026-11-24
- Strona agenta: wiedza, narzędzia usług i serwery MCP tylko do odczytu z informacją „ze skilla: …”, edytowalne zostają skille oraz uprawnienia (grupy wbudowane, budowanie). Formularz skilla zawęża serwer MCP do wybranych narzędzi.

## 0.11.0 — 2026-11-24
- Ośmiornica pod obciążeniem (`load`): szybszy ruch i więcej aktywnych macek, wariant statków, podsumowanie „W toku N, w kolejce M, dziś K”, odpytywanie co 5 s tylko na widocznej karcie. Wariant w Ustawieniach.

## 0.10.0 — 2026-11-24
- Karta „Narzędzia”: sekcja „Budowanie w XBPM” (zakresy usługi/skille/agenci/procesy, ostrzeżenie, zablokowane bez uprawnienia człowieka). Przycisk „Utwórz Architekta” został usunięty (Architekta składa się ręcznie z zakresów).

## 0.7.0 — 2026-11-24
- Agenci jak katalogi: widok jednego folderu (podfoldery i agenci jako kafelki, breadcrumb, kafelek „Wyżej”), bez drzewa i panelu obok. Dodawanie folderu/agenta to osobne podwidoki; przenoszenie przez przeciąganie kafelka na folder. Szukanie przeszukuje wszystkie foldery. Akcje kafelka nie nachodzą na nazwę.

## 0.6.0 — 2026-11-24
- Formularz skilla: sekcja „Wiedza wymagana przez skill”; karta Wiedza agenta pokazuje wiedzę ze skilli jako zaznaczoną i zablokowaną („Wymagane przez skill: …”); liczniki uwzględniają wiedzę skuteczną.

## 0.5.0 — 2026-11-24
- Lista agentów jako drzewo master-detail (rozwijanie na każdym poziomie, filtry Wszystkie/Composite/Singleton, szukanie zachowuje ścieżkę parentów), „Utwórz child agent”, karta „Dziedziczenie” (nadpisane pola, przywrócenie dziedziczenia, odłączenie).

## 0.9.2 — 2026-11-23
- Powiązani agenci skillu i wiedzy są linkami w osobnej karcie pod formularzem.

## 0.9.1 — 2026-11-23
- Karty agentów wyświetlają wszystkie liczniki bez uciętych fragmentów; etykiety są czytelniejsze.

## 0.9.0 — 2026-11-24
- Źródła wiedzy URL/repo mogą wybierać istniejące poświadczenie.

## 0.8.0 — 2026-11-23
- Akcję Duplikuj przeniesiono ze szczegółów agenta na kafelek listy; kopia pojawia się na liście bez opuszczania widoku.

## 0.7.0 — 2026-11-23
- Skill może wymagać serwerów MCP; po wybraniu skilla MCP są automatycznie zaznaczone i zablokowane w agencie.

## 0.6.0 — 2026-11-23
- Główne zadanie, Zasady i Forma wyniku zajmują osobne wiersze na pełną szerokość, by wygodnie edytować długie treści.

## 0.5.0 — 2026-11-23
- Główne zadanie agenta (edytor) w osobnym wierszu razem z zasadami i formą wyniku; skille, wiedza i narzędzia pod nim.
- `AgentSummary` pokazuje główne zadanie; „Otwórz agenta” — pełny podgląd tylko do odczytu w oknie (bez wychodzenia z procesu), z przyciskiem „Edytuj agenta”.

## 0.4.0 — 2026-11-23
- `AgentSummary`: podsumowanie agenta tylko do odczytu (rola, opis, model, pamięć, zasady, skille, narzędzia, wiedza) — obok ustawień kroku procesu.

## 0.3.0 — 2026-11-23
- Narzędzia: sekcje „Usługi zewnętrzne”, „Zewnętrzne serwery MCP”, „Wbudowane” zawsze widoczne (z licznikiem; pusta → odnośnik do dodania); serwer MCP można zawęzić do wybranych narzędzi (`mcp_servers[].tools`). Etykiety wbudowanych bez myślnika.
- Zasady, forma wyniku oraz instrukcje i wynik skilla w edytorze WYSIWYG (`RichTextField`); zasady: punkt = zasada, podpunkty zostają w jej treści (`markdownToRules`/`rulesToMarkdown`).
- Ośmiornica pokazuje model, pamięć, anonimizację, wiedzę i skille; animacje.

## 0.1.0 — 2026-11-22
- Karty agentów z robotem, tworzenie (podwidok), edytor z 8 bloczkami wokół robota, bloczki jako podwidoki.

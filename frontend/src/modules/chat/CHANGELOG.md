# CHANGELOG — F05 chat

## 0.17.0 (2027-01-02)
- Maskotka z klipem w trybie fotorealistycznym jest zdjęciem postaci z motywu.

## 0.16.0 (2027-01-02)
- Markdown: obraz `![opis](/api/files/id)` pokazuje się w odpowiedzi (pliki z narzędzi dodatków), a link do `/api/files/` pobiera plik.

## 0.15.0 (2026-12-31)
- Panel agenta: „Poprzednie rozmowy” przy tym samym elemencie (okno z szukaniem i stronami).

## 0.14.0 (2026-12-31)
- `CornerOctopus`: otwierana też skrótem Ctrl+. i ukrywana zgodnie z wyborem w „Moich ustawieniach”.

## 0.13.0 (2026-12-30)
- Przycisk „Wyślij” (i „Stop”) jest pod polem wpisywania, po prawej: czat, panel asystenta i czat osadzony.

## 0.12.0 (2026-12-30)
- `AssistantPanel` ma `extra(runId)`: treść pod odpowiedzią (w czacie na ekranie odczyty i koszt).

## 0.11.0 (2026-12-30)
- Styl „Pingwiny”: pingwin przy zadaniu i w edytorze procesu.

## 0.10.1 (2026-12-29)
- Historia rozmów zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.10.0 (2026-12-29)
- `AssistantPanel`: własne wysyłanie wiadomości (`send`) i cały ekran na telefonie. `CornerOctopus`: znacznik ośmiornicy ekranu.

## 0.9.1
- „Utworzone w tej rozmowie” nazywa elementy z dodatków (np. pilota) „Element dodatku”.

## 0.9.0 — 2026-12-27
- Kopie z `fork_self` w podczacie z podpisem „Rozdzielił pracę: kopia agenta”.

## 0.8.0 — 2026-12-27
- Zlecenie dla sub-agenta widać w rozmowie jako wpis „Zlecił robotę agentowi X” z poleceniem i stanem, także na żywo i po ponownym otwarciu rozmowy.
- Podczat tylko do odczytu `/agents/:id/chat/:rozmowa/sub/:przebieg` (`SubRunPage`): polecenie, przebieg na żywo (tekst, narzędzia), wynik, błąd, pliki i zlecenia zagnieżdżone. W asystencie i czacie na stronie przebieg rozwija się w miejscu.
- `toolsFrom`, `ToolList`, `Artifacts` przeniesione do `runParts.tsx`.

## 0.7.0 — 2026-12-26
- Ośmiornica w rogu (edytor procesu, zadanie manualne) i w `AgentWorking` jest ułożona w spinacz (`ClipOctopus`), a dymek wygląda jak z Windows 95. W stylu neuro ten sam kształt tworzy siatka neuronowa (`NeuralOctopus shape="clip"`).
- `AgentWorking`: plakietka „agent pracuje” dla formularza i schematu.
- `AgentControl` i `AgentPickerDialog`: ikona wybranego agenta ze zmianą (zadanie manualne, edytor procesu).

## 0.6.0 — 2026-12-25
- `AssistantPanel` działa przy dowolnym elemencie (zadanie, proces): rozmowę podaje `start`, do tego `labels`, `empty`, `actions` i `onWorking`.

## Niewydane
- „Wszystkie rozmowy”: tagi przy rozmowie (dodawanie z podpowiedzią tagów tej osoby, usuwanie krzyżykiem, klik w tag zawęża listę) i zwijany pasek filtrów (`FilterBar`) z ulubionymi i wyborem kilku tagów. Panel historii i ekran rozmowy bez zmian.
- `EmbeddedChat`: czat osadzony w treści z wymiennym źródłem rozmów (`ChatEndpoints`), np. komponent strony.
- Spinacz załącznika plików widoczny tylko dla agentów ze skilliem odczytu plików (wcześniej pokazywał się wyłączony z podpowiedzią).

## 0.4.1 — 2026-12-14
- Ośmiornica zapisu wie, co zrobiła: „Otworzono rozmowę" przy otwarciu rozmowy z zadania zamiast ogólnego „Zapisane!".

## 0.4.0 — 2026-12-14
- `AssistantPanel`: czat przy zadaniu (`AgentAnswer`, `LiveAnswer` do ponownego użycia).

## 0.3.0 (2026-12-09)
- Panel historii po prawej z ostatnimi rozmowami (8), gwiazdką i zmianą tytułu, przycisk ukrywania zawsze skrajnie po prawej w nagłówku. Strona `/agents/:id/chats` z szukaniem, stronami i usuwaniem. Okno ulubionych rozmów agenta.
- Pod polem wpisywania model i zajętość kontekstu. Przycisk załącznika wyłączony, gdy agent nie ma skilla z odczytem plików. Obrazy z wyników (SVG, PNG, JPG, GIF, WebP) pokazane pod odpowiedzią.

## 0.5.0 — 2026-12-08
- Przycisk włączania i wyłączania sceny pracy agenta w nagłówku rozmowy.

## 0.4.0 — 2026-12-08
- Rekordy obiektów w kontekście rozmowy.

## 0.3.0 - 2026-11-25
- Panel „Utworzone w tej rozmowie” (RelatedList, zwijany) z elementami zbudowanymi przez agenta-przewodnika (`GET /conversations/{id}/builder-items`), odświeżany po zakończeniu odpowiedzi. Bez elementów panel się nie pojawia.
- Markdown: `[nazwa](/ścieżka)` prowadzi wewnątrz aplikacji.

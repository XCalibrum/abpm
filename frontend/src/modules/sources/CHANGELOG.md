# sources (frontend)

## 0.12.2 (2026-12-31)
- Opis wskazówek dla agenta i uwaga o ograniczeniach dostępu (serwer MCP, usługa) są w podpowiedzi (i) przy etykiecie.

## 0.12.1 (2026-12-31)
- Pusta gałąź w drzewie źródła mówi, że nie ma kolejnych elementów, wcięta pod swoim elementem.

## 0.12.0 (2026-12-31)
- Sekcja „Synchronizacja”: ostatnie i następne pobranie, stany pozycji, postęp pobierania, „Pobierz ponownie”.
- Przez serwer MCP i usługę nie wkleja się linków (tylko gdy nie da się nic wylistować). Zamiast przepisu z przykładowego linku: pole „Wskazówki dla agenta”.
- Wybór ze źródła: loader, liczba znalezionych, „Wczytaj ponownie”, postęp dodawania.
- Dokumenty, próbne wyszukiwanie, szukanie powiązań i wybór „Dotyczy” pojawiają się dopiero, gdy jest z czego wybierać. Brakujące etykiety pól.

## 0.11.1 (2026-12-29)
- Globalna lista powiązań zgłasza stan czatowi na ekranie (`useAssistantList`).

## 0.11.0 (2026-12-28)
- Powiązanie z przebiegiem, rozmową, plikiem z Biblioteki albo rekordem: wybór w oknie z szukaniem, na liście odnośnik do elementu. `ResultKnowledgeCard`: wiedza przy wyniku.

## 0.10.0 (2026-12-28)
- Wpisy agenta w tle: pochodzenie przy wpisie, cudzy prywatny wpis bez treści, tylko do usunięcia.

## 0.9.0 (2026-12-28)
- Powiązania wiedzy: sekcja przy źródle i przy dokumencie (szukanie, strony, edycja, usunięcie), podwidoki dodania i edycji, strona szukania we wszystkich źródłach.

## 0.8.0 (2026-12-21)
- Źródło wiedzy „Pliki”: karta plików z przeciąganiem i upuszczaniem wielu plików (PDF, DOCX, DOC, zdjęcia, tekst), odrzucone pliki z przyczyną, szukanie i strony, pobranie i usunięcie. Podwidok pliku (`/config/knowledge/:id/files/:fileId`) z podglądem PDF i obrazu, tekstem DOCX i DOC, opisem do wyszukiwania, wersjami (pobranie, przywrócenie) i podmianą. Limity rozmiaru i rodzajów w formularzu źródła (`FileLimitsFields`).

## 0.7.0 — 2026-12-08
- Pole „Nowe linki” to zwykłe pole tekstowe, bo edytor WYSIWYG zmieniałby adresy.

## 0.6.0

- Odbiorcy z okna wyboru, bez karty „Kategorie zaawansowane”, w drzewie „wybrane niżej” i informacja o indeksowaniu całego katalogu.

## 0.5.0

- Zwijane karty zapamiętane między wizytami, pełne położenie dokumentu, własne kategorie (wiele na treść) z filtrem dokumentów.

## 0.4.0

- Tryb odświeżania w liście pozycji, zaznaczanie i odświeżanie zbiorcze.

## 0.3.0

- Bez rodzaju Confluence: dostęp (poświadczenie albo serwer MCP) wybiera się przy adresie, przeglądanie działa też przez MCP.

## 0.2.0

- Drzewo „Wybór ze źródła”: przestrzenie i strony, foldery i pliki albo odnośniki, z dodawaniem zaznaczonych.

## 0.1.0

- Źródło Confluence: wariant, dostęp przez poświadczenie albo serwer MCP z wyborem narzędzi odczytu.
- Ustawienia indeksu: częstość sprawdzania, odbiorcy treści, szablony i reguły kategorii.
- Pod formularzem: przepis pobierania, lista linków ze stanem, dokumenty i próbne wyszukiwanie.
- Podwidok dokumentu z sekcjami i poprawianiem kategorii.

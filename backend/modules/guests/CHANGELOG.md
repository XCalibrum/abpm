# CHANGELOG A52 guests

## 0.10.0 (2026-12-31)
- Grupy gości to wyłącznie listy osób z katalogu. Obiekty i rekordy nie są już źródłem gości.
- Formularz wypełniają dane gościa (nazwa, adres, język), `_guest` to id w katalogu, a `_guest.record_id` to teraz `_guest.id`.
- Migracja 0149 usuwa grupy z rekordów, gości spoza katalogu i dawne wypełnianie pól. Potrzebne osoby trzeba dodać w Gościach.

## 0.9.2 (2026-12-31)
- W „Używane przez” każda nazwa jest linkiem, także przy elementach dodatków.

## 0.9.1 (2026-12-31)
- Gość i grupa: „Informacje” są ostatnią sekcją, sekcje pod formularzem nie stykają się z nią.

## 0.9.0 (2026-12-31)
- Gość i grupa pokazują, kto i kiedy je utworzył oraz zmienił (lista i karta „Informacje”). Migracja 0145.

## 0.8.0 (2026-12-30)
- Wspólny katalog gości i grup (lista osób albo rekordy obiektu), API `/api/guest-catalog`.
- Usługa tylko wskazuje gości i grupy (`PUT …/access`), kod i blokada zostają osobne dla każdej usługi.
- Ważność kodu i sesji oraz wysyłka są wspólne dla XBPM. Zaproszenia do zaznaczonych albo wszystkich.
- Migracja 0144 przenosi dotychczasowych gości i źródła z rekordów.

## 0.7.0 (2026-12-30)
- `Letter.first`: pierwsza wiadomość do osoby, która nie była jeszcze zalogowana, idzie szablonem `guest_welcome`.

## 0.6.0 (2026-12-30)
- Goście elementów dodatków: rodzaj `x.<dodatek>` w API właściciela, ekran gości jako wspólny panel.

## 0.5.0 (2026-12-29)
- `set_source`: źródło gości z obiektu ustawiane narzędziem agenta, bez zmiany pozostałych ustawień i bez danych gości.
- Limit prób logowania liczony osobno dla każdej usługi i adresu IP.

## 0.4.0 (2026-12-29)
- Goście usługi „Strona”.

## 0.3.0 (2026-12-29)
- Goście z rekordów obiektu (port `Records`): pole e-mail, nazwy i języka, filtr, dostęp sprawdzany na żywo, powtórzony adres nie wchodzi.
- Wczytywanie rekordów na listę (`POST …/sync`), zaproszenia do wszystkich (`POST …/invite`) ze stanem wysyłki, pola formularza z rekordu (`prefill`).

## 0.2.0 (2026-12-29)
- Formularz wyzwalacza z dostępem „Gość z kodem”: trasy publiczne logowania, ekran kodu, podwidok „Goście”, most.
- Przełącznik „Wyślij mi kod” przy usłudze (`code_request`, domyślnie włączony).

## 0.1.0 (2026-12-29)
- Goście usług z formularzem i stroną: lista ręczna, kod jednorazowy (skrót do sprawdzania i kopia zaszyfrowana do pokazania), sesje, limity prób i wysyłki, audyt, API właściciela.
- Wysyłka kodu szablonem `guest_code` z ponowieniami i widocznym stanem (wysłany, błąd). Migracja `0141`.
- Logowanie (`request_code`, `login`, `authenticate`, `logout`) jest gotowe w module, trasy publiczne dojdą z ekranem logowania formularza.

# CHANGELOG A52 guests

## 0.2.0 (2026-12-29)
- Formularz wyzwalacza z dostępem „Gość z kodem”: trasy publiczne logowania, ekran kodu, podwidok „Goście”, most.
- Przełącznik „Wyślij mi kod” przy usłudze (`code_request`, domyślnie włączony).

## 0.1.0 (2026-12-29)
- Goście usług z formularzem i stroną: lista ręczna, kod jednorazowy (skrót do sprawdzania i kopia zaszyfrowana do pokazania), sesje, limity prób i wysyłki, audyt, API właściciela.
- Wysyłka kodu szablonem `guest_code` z ponowieniami i widocznym stanem (wysłany, błąd). Migracja `0141`.
- Logowanie (`request_code`, `login`, `authenticate`, `logout`) jest gotowe w module, trasy publiczne dojdą z ekranem logowania formularza.

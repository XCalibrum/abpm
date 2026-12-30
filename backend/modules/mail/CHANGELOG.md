# CHANGELOG A28 mail

## 0.6.0 (2026-12-30)
- Nowe szablony `welcome` (powitanie użytkownika) i `guest_welcome` (pierwsza wiadomość do gościa, z kodem), PL i EN.

## 0.5.2 (2026-12-29)
- Szablony: bez nazwy odbiorcy powitanie nie zostawia przecinka (samo „Dzień dobry!”).

## 0.5.1 (2026-12-29)
- Ciemny motyw wiadomości: linia nad stopką nie świeci już jasnym kolorem.

## 0.5.0 — 2026-12-29
- Wygląd wiadomości (`config["design"]`, bez migracji): logo, grafika w nagłówku, kolor, stopka, ramka także dla wiadomości agentów (domyślnie wyłączona).
- Szablony `password` i `guest_code` z tekstami PL i EN, wstawki `{nazwa}`, `{login}`, `{kod}`, `{link}`, `{usługa}`, `{ważny do}` (i angielskie odpowiedniki). Wartości wstawek nie są interpretowane jako Markdown ani HTML.
- `compose`, `wrap`, `merge`, `save_design`; `send(..., rich=...)` wysyła tekst, HTML i grafiki w wiadomości. Nowa zależność `markdown-it-py`.

## 0.4.0 — 2026-12-26
- `hold_minutes` w konfiguracji poczty (poczekalnia wiadomości agentów, domyślnie 0), `check_message` i `maybe_sent`.

## 0.3.1 — 2026-12-26
- Bliźniak (A43): `send` w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.

## Niewydane
- `agent_domains` w konfiguracji poczty: agent wysyła e-mail tylko do tych domen (puste = domena nadawcy, `*` = wszystkie), `agent_may_write_to`.

## 0.3.0 (2026-12-09)
- `send` przyjmuje wielu odbiorców, DW (`cc`), UDW (`bcc`), `reply_to` i treść HTML, zwraca liczbę adresatów (limit 20, temat w jednej linii).
- Agent wysyła pocztę narzędziem `send_email` (`app/mail_tools.py`), gdy skill ma grupę narzędzi wbudowanych `mail`. Nadawca i serwer z konfiguracji systemu, limit 10 wiadomości na uruchomienie, wpis audytu `mail.agent_send` (temat i liczby, bez adresów i treści).

## 0.2.0 (2026-12-08)
- Logowanie do skrzynki Poświadczeniem z sejfu zamiast własnego loginu i hasła: „Login i hasło” (AUTH) albo „Token” i OAuth2 (XOAUTH2, np. Microsoft 365). Migracja `0068` usuwa kolumnę z hasłem.
- Zmiana serwera, portu, szyfrowania albo certyfikatu odłącza poświadczenie. Poświadczenia używanego przez pocztę nie da się usunąć.

## 0.1.0 (2026-12-08)
- Wysyłka przez istniejące konto SMTP: STARTTLS albo TLS od początku (bez szyfrowania tylko serwer na tej samej maszynie), własny certyfikat CA, hasło zaszyfrowane i czyszczone po zmianie serwera lub loginu. Migracja `0067`.
- API trzyma moduł `identity` (`/api/auth/mail`, tylko `user.manage`), bo kto zmienia serwer poczty, ten widzi linki do ustawienia hasła.
- Bez narzędzi Budowniczego, tak jak całe zarządzanie kontami.

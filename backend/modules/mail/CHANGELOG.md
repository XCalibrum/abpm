# CHANGELOG A28 mail

## 0.2.0 (2026-12-08)
- Logowanie do skrzynki Poświadczeniem z sejfu zamiast własnego loginu i hasła: „Login i hasło” (AUTH) albo „Token” i OAuth2 (XOAUTH2, np. Microsoft 365). Migracja `0068` usuwa kolumnę z hasłem.
- Zmiana serwera, portu, szyfrowania albo certyfikatu odłącza poświadczenie. Poświadczenia używanego przez pocztę nie da się usunąć.

## 0.1.0 (2026-12-08)
- Wysyłka przez istniejące konto SMTP: STARTTLS albo TLS od początku (bez szyfrowania tylko serwer na tej samej maszynie), własny certyfikat CA, hasło zaszyfrowane i czyszczone po zmianie serwera lub loginu. Migracja `0067`.
- API trzyma moduł `identity` (`/api/auth/mail`, tylko `user.manage`), bo kto zmienia serwer poczty, ten widzi linki do ustawienia hasła.
- Bez narzędzi Budowniczego, tak jak całe zarządzanie kontami.

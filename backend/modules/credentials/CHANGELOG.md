# CHANGELOG — A06 credentials

## 0.10.0 (2027-01-01)
- Rodzaj `key_pair`: użytkownik z kluczem prywatnym (także zaszyfrowanym hasłem), np. do baz danych.

## 0.9.4 (2026-12-31)
- Obok `used_by` odpowiedź ma `used_to`: adresy widoków, w których poświadczenie jest używane (`UsageRef`).

## 0.9.3 (2026-12-30)
- Lista poświadczeń wczytuje się także wtedy, gdy któregoś sekretu nie da się odszyfrować.

## 0.9.2 — 2026-12-29

- Wyszukiwanie przyjmuje w `kind` kilka rodzajów po przecinku.

## 0.9.1 — 2026-12-26
- Bliźniak (A43): otwarcie poświadczenia (`resolve`) w przebiegu próbnym zawsze odmawia (`world.forbid`). Zwykła praca bez zmian.

## 0.9.0 — 2026-12-25
- `CredentialStore.version(cred_id)`: rodzaj i skrót wersji poświadczenia bez otwierania sekretu i bez audytu `credential.use`. Dla okresowych sprawdzeń, czy poświadczenie się zmieniło.

## 0.8.0 — 2026-12-23
- Rodzaj `sigv4` (podpis SigV4 każdego żądania): sekret `access_key_id`, `secret_access_key`, opcjonalnie `session_token`, ustawienia `region`, `service`, `path_encoding` (`double` albo `single`).

## 0.7.0 — 2026-12-19
- Odłączenie konta logowania w przeglądarce: `POST /credentials/{id}/oauth/disconnect` usuwa tokeny, zostaje klient i adresy, audyt `credential.disconnect`. Pole `connected` w odpowiedzi, `resolve` odłączonego daje `credential.oauth_expired`, zmiana adresów działa bez tokenu.

## 0.6.0 — 2026-12-15
- `export_spec` (rodzaj i ustawienia bez sekretu i bez `redirect_uri`) oraz `create_template`: poświadczenie bez sekretu (`has_secret` = fałsz), do uzupełnienia rotacją albo logowaniem. `resolve` takiego szablonu daje czytelny błąd `credential.empty`. Ponowne logowanie szablonu przyjmuje identyfikator klienta z formularza.

## 0.5.0 — 2026-12-14
- Rodzaj `oauth2_browser`: logowanie w przeglądarce z samego adresu systemu (RFC 9728 i 8414 albo OpenID, rejestracja klienta RFC 7591, PKCE). `resolve` odświeża token i zapisuje nowy. API `oauth/start` i `oauth/callback`.

## 0.4.0 — 2026-12-14
- OAuth2 client credentials: meta `client_auth` = `body` (domyślnie) albo `basic` (sekret klienta w nagłówku Basic).

## 0.3.0 — 2026-11-30
- `rotate` z pustym sekretem przy tym samym rodzaju zachowuje zapisany sekret (zmiana samych ustawień, np. adresu tokenu OAuth2). Limit długości wartości meta.

## 0.2.0 — 2026-11-24
- `PUT /credentials/{id}/secret` przyjmuje `kind`: zmiana sposobu autentykacji z kompletem danych nowego rodzaju.

## 0.1.1 — 2026-11-24
- Lista i szczegóły poświadczeń pokazują miejsca użycia; usunięcie uwzględnia usługi, MCP i źródła wiedzy.

## 0.1.0 — 2026-11-22
- Przeniesione z xbpm M20 (0.1.2): szyfrowanie AES-256-GCM z kontekstem id, rodzaje api_key/bearer/basic/oauth2.
- Nazwa czytelna dla człowieka (unikalna bez względu na wielkość liter, `PATCH` = zmiana nazwy); odwołania po id.
- `owner_id`; `resolve(cred_id, run_id)`; klucz instalacji z `ABPM_SECRET_KEY` albo pliku `var/secret.key`.

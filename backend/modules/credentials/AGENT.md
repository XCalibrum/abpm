# A06 — credentials (sejf poświadczeń)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md) · status: PROGRESS.md

**wersja kontraktu:** 0.9.0 · **Źródło:** kopia — xbpm `modules/credentials` (`service.py`, `router.py`),
`app/core/crypto.py`, `app/core/text.py`, `ResolvedCredential` z `modules/blocks/ports.py`. Zmiany:
nazwa ludzka zamiast identyfikatora technicznego (odwołania po id), `owner_id`, klucz z pliku.

## (a) Cel
Bezpieczne przechowywanie poświadczeń do usług zewnętrznych — sekret tylko do zapisu.

## (b) Kontrakt
**provides**
- `CredentialStore.resolve(cred_id, run_id=None) -> ResolvedCredential` — jedyny odczyt sekretu
- `CredentialStore.version(cred_id) -> (rodzaj, skrót)`: czy poświadczenie się zmieniło, bez otwierania sekretu i bez audytu
- `create`, `rotate`, `get`, `search`, `to_dict`, `KINDS`, `UsageCheck`; encja `Credential` (`Owned`)
- API (`credential.manage`): `GET/POST /api/credentials`, `GET /api/credentials/{id}` (metadane), `PATCH /api/credentials/{id}` (nazwa),
  `PUT /api/credentials/{id}/secret` (rotacja), `DELETE /api/credentials/{id}`, `GET /api/credentials/kinds`

**requires:** A03, A04, core (crypto, errors, text) · **api_requires:** A03

## (c) Jak działa
1. Sekret szyfrowany AES-256-GCM z kontekstem `credential:<id>` — szyfrogramu nie da się przenieść.
2. Klucz instalacji: `ABPM_SECRET_KEY` albo plik `<data_dir>/secret.key` tworzony przy pierwszym
   starcie (`Settings.resolved_secret_key`); rotacja: `ABPM_SECRET_KEY_PREVIOUS`.
3. API zwraca tylko metadane (`has_secret`); każde użycie → audyt `credential.use` z `run_id`.
4. Usunięcie blokują sprawdzenia `container.credential_usage` (usługi — A07, serwery MCP — A08,
   źródła wiedzy — A10); lista i szczegóły pokazują `used_by`.
5. `oauth2_browser` (`oauth_login.py`): użytkownik loguje się u dostawcy, tokeny trafiają do sejfu, `resolve` je odświeża.
   Rozpoczęte logowania są w pamięci procesu (10 minut). Stan wiąże powrót z użytkownikiem, który zaczął.
   Serwer bez `expires_in` (Salesforce): przy tokenie odświeżania przyjmujemy 15 minut życia (`ASSUMED_LIFETIME`)
   i odświeżamy zawczasu, a odświeżenie bez nowego tokenu odświeżania zostawia dotychczasowy.
6. Szablon z pliku (`create_template`) ma ustawienia, ale pusty sekret. Lista pokazuje go ze znakiem „Wymaga autoryzacji”.
7. Agent nigdy nie dostaje sekretu: używa go wywołanie narzędzia MCP po stronie XBPM (A08).

## (d) Granice — czego moduł NIE robi
- Nie nakłada poświadczeń na żądania do usług (A07). Jedyne wywołania wychodzące to logowanie i odświeżanie `oauth2_browser`.
- Brak narzędzia CLI do przeszyfrowania danych po rotacji (dojdzie z kopią zapasową).

## (e) Kryteria akceptacji i testy
- [x] sekret nie wraca z API i nie trafia jawnie do bazy ani audytu
- [x] walidacja per rodzaj; nazwa unikalna bez względu na wielkość liter
- [x] szyfrogram nie do przeniesienia; rotacja; usunięcie zablokowane przy użyciu
- [x] plik klucza tworzony raz; poprzedni klucz odszyfrowuje po rotacji (`tests/test_config.py`)
- Komenda: `cd backend && .venv/Scripts/python -m pytest modules/credentials tests/test_config.py`

## (f) Referencje
- PLAN-REALIZACJI.md: Faza 1 p.6; AGENT-COMMON §5

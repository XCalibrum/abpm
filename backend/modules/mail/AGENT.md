# A28 mail (poczta wychodząca)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**Cel:** XBPM wysyła wiadomości przez istniejące konto SMTP. Nie jest serwerem poczty i niczego nie odbiera.

**provides:** `load`, `save`, `get_row`, `to_dict`, `MailConfig`, `send`, `normalize_address`, encja `MailSettings`.
**requires:** core (db, errors, crypto, outbound).

**Reguły:** hasło tylko po zweryfikowanym TLS (`none` wyłącznie dla loopback). Zmiana serwera, portu, szyfrowania,
loginu albo certyfikatu usuwa zapisane hasło. Adres aplikacji do linków pochodzi z konfiguracji, nigdy z żądania.

**Testy:** `cd backend && .venv/Scripts/python -m pytest modules/mail`

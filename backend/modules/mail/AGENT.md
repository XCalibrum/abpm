# A28 mail (poczta wychodząca)

> Wspólne ustalenia: [AGENT-COMMON.md](../../../docs/AGENT-COMMON.md)

**Cel:** XBPM wysyła wiadomości przez istniejące konto SMTP. Nie jest serwerem poczty i niczego nie odbiera.

**provides:** `load`, `save`, `get_row`, `to_dict`, `MailConfig`, `send`, `deliver` (gotowa wiadomość albo sam test logowania), `resolve_host`, `normalize_address`, port `MailAuthPort`
z `MailAuth`, encja `MailSettings`.
**requires:** core (db, errors, outbound). Poświadczenia wchodzą portem (`app/mail_auth.py`), bo import dałby cykl.

**Wygląd wiadomości:** `design.py`, `templates.py`, `render.py`. Logo, zdjęcia, języki i tłumaczenia (`mail:<szablon>:subject|body`,
`mail:footer`) dokłada `app/mail_content.py`, bo moduł ich nie widzi. Nowa wiadomość systemowa = wpis w `templates.py`, `compose` z
`locales` od najważniejszego (odbiorca, usługa). Wartości wstawek nigdy nie przechodzą przez Markdown.

**Reguły:** sekret tylko po zweryfikowanym TLS (`none` wyłącznie dla loopback). Zmiana serwera, portu, szyfrowania
albo certyfikatu odłącza poświadczenie. Wskazać je może tylko ktoś z `credential.manage`, kto je widzi. Adres aplikacji do linków pochodzi z konfiguracji, nigdy z żądania.

**Testy:** `cd backend && .venv/Scripts/python -m pytest modules/mail`

# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from modules.anonymizer import anonymize


def test_email_phone_ip_masked_with_stable_markers():
    out = anonymize(
        "Pisz do jan@firma.pl lub +48 600 700 800; jan@firma.pl też, serwer 10.0.0.12, ola@x.com"
    )
    assert out == "Pisz do [EMAIL-1] lub [TELEFON-1]; [EMAIL-1] też, serwer [IP-1], [EMAIL-2]"


def test_checksummed_numbers_only_when_valid():
    assert anonymize("PESEL 44051401359") == "PESEL [PESEL-1]"
    assert anonymize("PESEL 44051401358") == "PESEL 44051401358"  # zła suma — to nie PESEL
    assert anonymize("NIP 526-104-08-28") == "NIP [NIP-1]"
    assert anonymize("karta 4111 1111 1111 1111") == "karta [KARTA-1]"
    assert anonymize("konto PL61 1090 1014 0000 0712 1981 2874") == "konto [IBAN-1]"


def test_plain_text_and_empty_untouched():
    assert anonymize("Zamówienie nr 12345 gotowe") == "Zamówienie nr 12345 gotowe"
    assert anonymize("") == ""

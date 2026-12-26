# SPDX-License-Identifier: LicenseRef-ABPM
"""Polskie nazwy pól z sekretami są maskowane tak samo jak angielskie."""

from __future__ import annotations

import json

import pytest

from app.core.redaction import MASK, redact, redact_text


@pytest.mark.parametrize(
    "key", ["haslo", "Hasło", "haslo_do_banku", "sekret", "klucz_api", "klucz prywatny"]
)
def test_polish_secret_names_are_masked(key: str):
    assert redact({key: "zmyslone-1"}) == {key: MASK}
    assert "zmyslone-1" not in redact_text(f"{key}: zmyslone-1")


@pytest.mark.parametrize("key", ["sekretarz", "sekretariat", "klucz", "klucz_klienta"])
def test_ordinary_polish_words_stay(key: str):
    assert redact({key: "Anna"}) == {key: "Anna"}
    assert redact_text(f"{key}: Anna") == f"{key}: Anna"


def test_masked_json_text_is_still_json():
    text = json.dumps({"token": "zmyslone-1", "haslo": "zmyslone-2", "kwota": 5})
    assert json.loads(redact_text(text)) == {"token": MASK, "haslo": MASK, "kwota": 5}

# SPDX-License-Identifier: LicenseRef-ABPM
"""Zapasowe podsumowanie przebiegu (gdy AI nie odpowie): pierwszy wiersz, który coś mówi."""

from modules.engine.service import _first_line


def test_params_header_is_skipped():
    text = "Parametry procesu:\n- Konto: Nordwind Logistyka\n- Cel spotkania: Hamburg"
    assert _first_line(text) == "Konto: Nordwind Logistyka"


def test_plain_input_keeps_its_first_line():
    assert _first_line("## Wniosek 7\nreszta") == "Wniosek 7"
    assert _first_line("x" * 200).endswith("…")

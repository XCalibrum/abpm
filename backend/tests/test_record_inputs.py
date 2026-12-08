# SPDX-License-Identifier: LicenseRef-ABPM
"""Rekord obiektu jako wejście procesu i kontekst: parametr „record”, tekst rekordu, lista procesów dla rekordu."""

from __future__ import annotations

from modules.chat.service import RECORDS_HEADER, compose_prompt
from modules.forms import Form, FormField, FormSection, validate_values


def _form() -> Form:
    field = FormField(label="Klient", type="record", object_id="obj-1")
    return Form(sections=[FormSection(fields=[field])])


def test_parametr_rekord_zachowuje_obiekt_i_przyjmuje_id() -> None:
    form = _form()
    assert form.all_fields()[0].object_id == "obj-1"
    clean, issues = validate_values(form, {"klient": "rec-1"})
    assert clean == {"klient": "rec-1"} and not issues


def test_parametr_rekord_jest_wymagany_i_nie_przyjmuje_innych_ksztaltow() -> None:
    assert validate_values(_form(), {})[1][0].code == "forms.required"
    assert validate_values(_form(), {"klient": {"id": "x"}})[1][0].code == "forms.invalid"


def test_object_id_nie_zostaje_w_innych_polach() -> None:
    assert FormField(label="Nazwa", type="text", object_id="obj-1").object_id == ""


def test_czat_dopisuje_rekordy_pod_wiadomoscia() -> None:
    prompt = compose_prompt("Sprawdź", [], ["Rekord obiektu „Klient”: Acme (id: r1)"])
    assert prompt.startswith("Sprawdź\n\n" + RECORDS_HEADER)
    assert "Acme" in prompt

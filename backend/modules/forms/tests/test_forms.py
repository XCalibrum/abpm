# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest
from pydantic import ValidationError

from modules.forms import Form, summarize, validate_values


def _form() -> Form:
    return Form.model_validate(
        {
            "sections": [
                {
                    "title": "Dane",
                    "fields": [
                        {"label": "Kwota zł", "type": "number"},
                        {"label": "Kwota zł", "type": "text", "required": False},
                        {"label": "Typ", "type": "choice", "options": ["A", "B"]},
                        {
                            "label": "Tagi",
                            "type": "multi",
                            "options": ["x", "y"],
                            "required": False,
                        },
                        {"label": "Termin", "type": "date", "required": False},
                        {"label": "Zgoda", "type": "boolean"},
                    ],
                }
            ]
        }
    )


def test_keys_come_from_labels_and_are_unique():
    keys = [f.key for f in _form().all_fields()]
    assert keys[:2] == ["kwota_zl", "kwota_zl_2"] and len(set(keys)) == len(keys)


def test_key_stays_when_label_changes():
    form = _form()
    data = form.model_dump()
    data["sections"][0]["fields"][0]["label"] = "Zupełnie inna etykieta"
    assert Form.model_validate(data).all_fields()[0].key == "kwota_zl"


def test_choice_needs_options_and_unique_explicit_keys():
    with pytest.raises(ValidationError):
        Form.model_validate({"sections": [{"fields": [{"label": "X", "type": "choice"}]}]})
    with pytest.raises(ValidationError):
        Form.model_validate(
            {"sections": [{"fields": [{"label": "A", "key": "k"}, {"label": "B", "key": "k"}]}]}
        )


def test_validate_values_cleans_types_and_drops_unknown():
    clean, issues = validate_values(
        _form(),
        {
            "kwota_zl": "12,5",
            "typ": "A",
            "tagi": ["x", "x"],
            "termin": "2026-02-03",
            "zgoda": True,
            "obce": 1,
        },
    )
    assert issues == []
    assert clean == {
        "kwota_zl": 12.5,
        "typ": "A",
        "tagi": ["x"],
        "termin": "2026-02-03",
        "zgoda": True,
    }


def test_validate_values_reports_required_and_invalid():
    clean, issues = validate_values(
        _form(), {"typ": "Z", "termin": "2026-13-40", "kwota_zl": "abc"}
    )
    assert {i.params["field"] for i in issues} == {"kwota_zl", "typ", "termin"}
    assert "typ" not in clean


def test_summarize_reads_like_a_list():
    text = summarize(_form(), {"kwota_zl": 5, "typ": "B", "zgoda": False})
    assert "- Kwota zł: 5" in text and "- Typ: B" in text and "- Zgoda: nie" in text


def test_display_fields_have_no_values_and_are_skipped():
    form = Form.model_validate(
        {
            "sections": [
                {
                    "fields": [
                        {"label": "", "type": "spacer", "required": True},
                        {"label": "Wstęp", "type": "info", "value": " **Sprawdź dane** "},
                        {"label": "Imię", "type": "text"},
                    ]
                }
            ]
        }
    )
    spacer, info, name = form.all_fields()
    assert not spacer.required and not info.required and info.value == "**Sprawdź dane**"
    assert [f.key for f in form.input_fields()] == [name.key] and spacer.key != info.key
    clean, issues = validate_values(form, {"imie": "Ala", spacer.key: "x", info.key: "y"})
    assert not issues and clean == {"imie": "Ala"}
    assert summarize(form, clean) == "- Imię: Ala"
    assert not Form.model_validate({"sections": [{"fields": [{"type": "spacer"}]}]}).input_fields()
    assert Form.model_validate({"sections": [{"fields": [{"type": "spacer"}]}]}).empty


def test_label_still_required_for_input_fields():
    with pytest.raises(ValidationError):
        Form.model_validate({"sections": [{"fields": [{"label": "", "type": "text"}]}]})


def test_table_field_columns_selection_and_summary():
    form = Form.model_validate(
        {
            "sections": [
                {
                    "fields": [
                        {
                            "label": "Zadania",
                            "type": "table",
                            "select": "one",
                            "columns": [{"label": "Klucz"}, {"label": "Tytuł"}],
                        }
                    ]
                }
            ]
        }
    )
    field = form.all_fields()[0]
    assert [c.key for c in field.columns] == ["klucz", "tytul"]
    rows = [{"klucz": "A-1", "tytul": "x", "obce": "y"}]
    clean, issues = validate_values(form, {"zadania": rows})
    assert not issues and clean == {"zadania": [{"klucz": "A-1", "tytul": "x"}]}
    assert "A-1" in summarize(form, clean) and "abpm-table" in summarize(form, clean)
    _, issues = validate_values(form, {"zadania": []})
    assert [i.code for i in issues] == ["forms.required"]
    _, issues = validate_values(form, {"zadania": [rows[0], rows[0]]})
    assert issues  # „jeden” nie przyjmuje dwóch wierszy
    with pytest.raises(ValidationError):
        Form.model_validate({"sections": [{"fields": [{"label": "T", "type": "table"}]}]})


def test_read_only_form_makes_every_field_not_editable():
    form = Form.model_validate(
        {
            "read_only": True,
            "sections": [{"fields": [{"label": "Kwota", "type": "number", "editable": True}]}],
        }
    )
    assert all(f.editable is False for f in form.all_fields())
    editable = Form.model_validate(
        {"sections": [{"fields": [{"label": "Kwota", "type": "number"}]}]}
    )
    assert editable.all_fields()[0].editable is True


def test_table_columns_and_look_have_safe_defaults_and_validate():
    form = Form.model_validate(
        {
            "sections": [
                {
                    "fields": [
                        {
                            "label": "Kursy",
                            "type": "table",
                            "columns": [
                                {"label": "Waluta"},
                                {
                                    "label": "Kurs",
                                    "align": "right",
                                    "format": "number",
                                    "width": "narrow",
                                },
                            ],
                            "striped": False,
                            "compact": True,
                        }
                    ]
                }
            ]
        }
    )
    field = form.all_fields()[0]
    assert [c.align for c in field.columns] == ["left", "right"]
    assert field.columns[1].format == "number" and field.columns[0].width == "auto"
    assert field.show_header is True and field.striped is False and field.compact is True
    with pytest.raises(ValidationError):
        Form.model_validate(
            {
                "sections": [
                    {
                        "fields": [
                            {
                                "label": "T",
                                "type": "table",
                                "columns": [{"label": "A", "align": "middle"}],
                            }
                        ]
                    }
                ]
            }
        )


def test_const_table_keeps_typed_rows_per_tuple_and_drops_foreign_keys():
    form = Form.model_validate(
        {
            "read_only": True,
            "sections": [
                {
                    "fields": [
                        {
                            "label": "Słownik",
                            "type": "table",
                            "source": "const",
                            "select": "none",
                            "columns": [
                                {"label": "Kod", "key": "kod"},
                                {"label": "Opis", "key": "opis"},
                            ],
                            "rows": [{"kod": "A", "opis": "Pierwszy", "obce": "x"}, {"kod": "B"}],
                        },
                        {
                            "label": "Z kroku",
                            "type": "table",
                            "source": "step",
                            "step": "s1",
                            "part": "table",
                            "columns": [{"label": "X"}],
                            "rows": [{"x": "1"}],
                        },
                    ]
                }
            ],
        }
    )
    const, step = form.all_fields()
    assert const.rows == [{"kod": "A", "opis": "Pierwszy"}, {"kod": "B"}]
    assert step.rows == []  # wiersze tylko przy źródle „stała”


def _one(**field: object) -> Form:
    return Form.model_validate({"sections": [{"fields": [{"label": "Pole", **field}]}]})


def _check(form: Form, value: object) -> tuple[dict, list]:
    return validate_values(form, {"pole": value})


def test_number_range_rejects_out_of_bounds_and_keeps_unit():
    form = _one(type="number", min=1, max=10, step_by=0.5, unit="szt.")
    assert _check(form, "5")[0] == {"pole": 5}
    assert _check(form, "11")[1][0].message.startswith("Pole: podaj liczbę od 1 do 10")
    assert _check(form, 0)[1]
    assert form.all_fields()[0].unit == "szt."
    with pytest.raises(ValidationError):
        _one(type="number", min=5, max=1)


def test_date_formats_and_range():
    assert _check(_one(type="date"), "2026-11-24")[0] == {"pole": "2026-11-24"}
    assert _check(_one(type="date"), "2026-11-24T10:00")[1]
    dt = _one(type="date", date_format="datetime", min_date="2026-01-01T00:00")
    assert _check(dt, "2026-11-24T10:30")[0] == {"pole": "2026-11-24T10:30"}
    assert _check(dt, "2025-12-31T23:59")[1]
    assert _check(_one(type="date", date_format="time"), "09:30")[0] == {"pole": "09:30"}
    assert _check(_one(type="date", date_format="time"), "25:00")[1]
    with pytest.raises(ValidationError):
        _one(type="date", min_date="2026-02-30")
    with pytest.raises(ValidationError):
        _one(type="date", min_date="2026-12-01", max_date="2026-01-01")


def test_old_string_options_migrate_with_key_equal_label():
    field = _one(type="choice", options=["A", "B"]).all_fields()[0]
    assert [(o.key, o.label) for o in field.options] == [("A", "A"), ("B", "B")]
    assert _check(_one(type="choice", options=["A", "B"]), "B")[0] == {"pole": "B"}


def test_option_key_is_generated_from_label_and_stored_as_value():
    form = _one(
        type="choice",
        options=[
            {"label": "Wysoki priorytet"},
            {"label": "Wysoki  priorytet!"},
            {"label": "Niski"},
        ],
    )
    field = form.all_fields()[0]
    assert [o.key for o in field.options] == ["wysoki_priorytet", "wysoki_priorytet_2", "niski"]
    clean, issues = _check(form, "wysoki_priorytet")
    assert clean == {"pole": "wysoki_priorytet"} and not issues
    assert _check(form, "Niski")[0] == {"pole": "niski"}  # etykieta (np. od AI) trafia jako klucz
    assert _check(form, "nieznana")[1]
    assert summarize(form, clean) == "- Pole: Wysoki priorytet"


def test_key_stays_when_option_label_changes_and_duplicates_are_errors():
    data = _one(type="choice", options=[{"label": "Pierwsza"}]).model_dump()
    data["sections"][0]["fields"][0]["options"][0]["label"] = "Zmieniona"
    assert Form.model_validate(data).all_fields()[0].options[0].key == "pierwsza"
    with pytest.raises(ValidationError):
        _one(type="choice", options=[{"key": "a", "label": "X"}, {"key": "a", "label": "Y"}])
    with pytest.raises(ValidationError):
        _one(type="choice", options=[{"label": "X"}, {"label": "X"}])


def test_multi_unknown_key_rejected_and_const_must_be_an_option():
    form = _one(type="multi", options=["x", "y"])
    assert _check(form, ["x", "y"])[0] == {"pole": ["x", "y"]}
    assert _check(form, ["x", "z"])[1]
    with pytest.raises(ValidationError):
        _one(type="choice", options=["x"], source="const", value="nie_ma")
    assert _one(type="choice", options=["x"], source="const", value="x")


def test_text_max_length_and_pattern():
    form = _one(type="text", max_length=5, pattern=r"^[A-Z]+$")
    assert _check(form, "ABC")[0] == {"pole": "ABC"}
    assert _check(form, "ABCDEFG")[1]
    assert _check(form, "abc")[1]
    with pytest.raises(ValidationError):
        _one(type="text", pattern="(")


def test_info_text_is_static_or_ai_with_requirement():
    static = _one(type="info", value="  **Uwaga**  ").all_fields()[0]
    assert (static.value, static.ai) == ("**Uwaga**", False)
    ai = _one(
        type="info", ai=True, prompt="Podsumuj wynik w trzech zdaniach", value="x"
    ).all_fields()[0]
    assert ai.ai and ai.prompt and ai.value == ""
    spacer = _one(type="spacer", ai=True, prompt="x", label="").all_fields()[0]
    assert not spacer.ai and spacer.prompt == ""


def test_section_alignment_defaults_and_validation() -> None:
    form = Form.model_validate({"sections": [{"fields": []}]})
    assert (form.sections[0].halign, form.sections[0].valign) == ("left", "top")
    aligned = Form.model_validate({"sections": [{"halign": "center", "valign": "bottom"}]})
    assert aligned.model_dump()["sections"][0]["halign"] == "center"
    with pytest.raises(ValidationError):
        Form.model_validate({"sections": [{"halign": "justify"}]})


def test_image_field_is_display_only_with_crop_and_width():
    form = Form.model_validate(
        {
            "sections": [
                {
                    "fields": [
                        {
                            "type": "image",
                            "image_id": "abc",
                            "crop": {"x": 0.25, "y": 0.25, "w": 0.25, "h": 0.25},
                            "width": 120,
                            "value": "x",
                            "required": True,
                        },
                        {"type": "text", "label": "Imię", "image_id": "zzz", "width": 5},
                    ]
                }
            ]
        }
    )
    img, text = form.all_fields()
    assert img.key == "grafika" and not img.required and not img.is_input and img.value == ""
    assert img.crop is not None and img.crop.w == 0.25 and img.width == 120
    assert form.input_fields() == [text] and text.image_id == "" and text.width == 0


def test_image_crop_must_fit_inside_image():
    with pytest.raises(ValueError):
        Form.model_validate(
            {
                "sections": [
                    {"fields": [{"type": "image", "image_id": "a", "crop": {"x": 0.8, "w": 0.5}}]}
                ]
            }
        )

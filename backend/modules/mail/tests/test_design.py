# SPDX-License-Identifier: LicenseRef-ABPM
"""Wygląd wiadomości i szablony (zmyślone dane)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.core.errors import DomainError
from app.core.outbound import OutboundPolicy
from modules import mail
from tests.smtp_fake import FakeSmtp, running

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40
LINK = "https://xbpm.firma.test/public/password#abc_DEF-1"


def _values(**changes: str) -> dict[str, str]:
    return {**mail.sample_values("pl", "https://xbpm.firma.test"), "link": LINK, **changes}


def _compose(
    design: mail.Design | None = None,
    locales: tuple[str, ...] = ("pl",),
    main: str = "pl",
    translations: dict[str, dict[str, str]] | None = None,
    key: str = "password",
    **values: str,
) -> mail.Composed:
    return mail.compose(
        key, design or mail.Design(), _values(**values), list(locales), main, translations or {}
    )


def test_builtin_message_has_button_text_and_frame():
    out = _compose()
    assert out.subject == "XBPM: ustaw hasło"
    assert f'href="{LINK}"' in out.rich.html and "Ustaw hasło</a>" in out.rich.html
    assert LINK in out.text and "**" not in out.text and "##" not in out.text
    assert 'role="presentation"' in out.rich.html and mail.DEFAULT_COLOR in out.rich.html
    assert "prefers-color-scheme: dark" in out.rich.html
    assert out.rich.images == () and "<img" not in out.rich.html  # brak logo to nie błąd


def test_code_is_plain_text_to_copy():
    out = _compose(key="guest_code", kod="K7MP-4XQ9")
    assert "K7MP-4XQ9</td>" in out.rich.html and "K7MP-4XQ9" in out.text
    assert out.subject == "Twój kod dostępu: Rezerwacja wizyty"


@pytest.mark.parametrize(
    "name",
    [
        '<img src=x onerror="alert(1)">',
        "[kliknij](https://zly.test/x)",
        '"><a href="https://zly.test">x</a>',
        "**{link}** {kod}",
        "zzxbpm0zz",
        "<https://zly.test>",
    ],
)
def test_guest_name_cannot_inject_markup(name):
    out = _compose(key="guest_code", nazwa=name, kod="K7MP-4XQ9")
    assert 'href="https://zly.test' not in out.rich.html
    assert "<img src=x" not in out.rich.html and '"><a href' not in out.rich.html
    assert name.split("\n")[0][:5] in out.text


def test_name_cannot_become_a_link_target():
    design = mail.Design(templates={"password": {"body": "[zobacz]({nazwa}) {link}"}})
    out = _compose(design, nazwa="https://zly.test")
    assert 'href="https://zly.test"' not in out.rich.html and 'href="#"' in out.rich.html


def test_new_lines_stay_out_of_subject():
    out = _compose(key="guest_code", usługa="Wizyta\r\nBcc: obcy@zewnatrz.test\u2028x")
    assert "\r" not in out.subject and "\n" not in out.subject and "\u2028" not in out.subject


def test_missing_translation_falls_back():
    design = mail.Design(templates={"password": {"subject": "Hasło", "body": "Po naszemu {link}"}})
    # niemiecki bez tłumaczenia: język usługi (angielski), potem główny
    assert _compose(design, locales=("de", "en")).subject == "XBPM: set your password"
    assert _compose(design, locales=("de",)).subject == "Hasło"
    german = {"de": {"subject": "Passwort", "body": "Hallo {name}: {link}"}}
    assert _compose(design, locales=("de",), translations=german).subject == "Passwort"
    # tłumaczenie, które zgubiło link, nie może pójść
    broken = {"de": {"body": "Hallo"}}
    assert LINK in _compose(design, locales=("de",), translations=broken).text
    # własny tekst jest w języku głównym, angielski odbiorca dostaje gotowy angielski
    assert "Set the password" in _compose(design, locales=("en",)).text


def test_footer_with_formatting_and_translation():
    design = mail.Design(footer="**Firma Testowa**\n\n[Strona](https://firma.test)")
    out = _compose(design, translations={"en": {"footer": "Test Company"}}, locales=("pl",))
    assert "<strong>Firma Testowa</strong>" in out.rich.html
    assert 'href="https://firma.test"' in out.rich.html
    assert out.text.endswith("-- \nFirma Testowa\n\nStrona (https://firma.test)\n")
    english = _compose(design, translations={"en": {"footer": "Test Company"}}, locales=("en",))
    assert "Test Company" in english.text


def test_raw_html_and_images_in_template_are_not_rendered():
    design = mail.Design(footer="<script>alert(1)</script> ![x](https://zly.test/p.png)")
    out = _compose(design)
    assert "<script>" not in out.rich.html and "<img" not in out.rich.html


def test_design_validation():
    current = mail.Design()
    for bad in (
        {"color": "red; background:url(x)"},
        {"logo_id": "../x"},
        {"templates": {"password": {"body": "bez odnośnika"}}},
        {"templates": {"password": {"subject": "a\nb"}}},
        {"templates": {"inna": {"subject": "a"}}},
    ):
        with pytest.raises(DomainError):
            mail.merge(current, bad)
    own = mail.merge(current, {"templates": {"password": {"body": "Tu: {link}"}}})
    assert own.templates == {"password": {"body": "Tu: {link}"}}
    assert mail.merge(own, {"templates": {"password": {"body": ""}}}).templates == {}


async def test_message_goes_out_with_text_html_and_embedded_images():
    logo = mail.Picture(PNG, "image/png", 200, 80)
    out = mail.compose("password", mail.Design(), _values(), ["pl"], "pl", {}, logo=logo)
    async with running(FakeSmtp()) as server:
        cfg = mail.MailConfig(
            host="127.0.0.1", port=server.port, security="none", from_address="x@firma.test"
        )
        await mail.send(
            cfg, OutboundPolicy(), "jan@firma.test", out.subject, out.text, rich=out.rich
        )
    [message] = server.messages
    assert message.get_content_type() == "multipart/alternative"
    assert LINK in message.get_body(("plain",)).get_content()
    related = list(message.iter_parts())[1]
    assert related.get_content_type() == "multipart/related"
    html_part, image = list(related.iter_parts())
    assert (
        'src="cid:logo@xbpm"' in html_part.get_content()
        and 'width="120"' in html_part.get_content()
    )
    assert image["Content-ID"] == "<logo@xbpm>" and image.get_content() == PNG
    assert "data:image/png;base64," in out.preview_html()


def test_unusable_pictures_are_left_out():
    big = mail.Picture(b"x" * (mail.MAX_IMAGE_BYTES + 1), "image/png", 10, 10)
    webp = mail.Picture(PNG, "image/webp", 10, 10)
    out = mail.compose(
        "password", mail.Design(), _values(), ["pl"], "pl", {}, logo=big, header=webp
    )
    assert out.rich.images == ()


def test_agent_message_is_wrapped():
    design = mail.Design(footer="Stopka firmy")
    text, rich = mail.wrap("Dzień dobry <b>\n\nDruga", design, "pl", is_html=False)
    assert (
        "&lt;b&gt;" in rich.html and "Stopka firmy" in rich.html and text.endswith("Stopka firmy\n")
    )
    text, rich = mail.wrap(
        "<html><body><p>Raz</p><style>x{}</style></body></html>",
        replace(design, footer=""),
        "pl",
        is_html=True,
    )
    assert text == "Raz\n" and rich.html.count("<body") == 1

# SPDX-License-Identifier: LicenseRef-ABPM
"""Odbiorcy treści źródła: użytkownicy, role i grupy użytkowników."""

from modules.sources.index import Viewer, allowed


def test_pusta_lista_to_wszyscy() -> None:
    assert allowed({}, Viewer("u1"), "owner")


def test_grupa_wpuszcza_swoich_czlonkow() -> None:
    audience = {"groups": ["g1"]}
    assert allowed(audience, Viewer("u1", group_ids=frozenset({"g1"})), "owner")
    assert not allowed(audience, Viewer("u2", group_ids=frozenset({"g2"})), "owner")
    assert not allowed(audience, Viewer("u3"), "owner")


def test_wlasciciel_widzi_zawsze() -> None:
    assert allowed({"groups": ["g1"]}, Viewer("owner"), "owner")

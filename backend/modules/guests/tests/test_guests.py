# SPDX-License-Identifier: LicenseRef-ABPM
"""Goście z kodem jednorazowym: właściciel, logowanie, sesje, limity i wysyłka."""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select, update

from app.core import codes, crypto
from app.core.db import utcnow
from app.core.errors import DomainError, Forbidden
from modules import audit, identity, mail
from modules.guests import Guest, GuestSession, Letter, reseal
from modules.pages.tests.test_navigation import _page
from modules.pages.tests.test_public import _enable
from modules.triggers.tests.test_form_trigger import INPUTS, _form, _setup

IP = "10.0.0.1"


class FakeMailer:
    """Poczta w pamięci: zapisuje listy, a ``fail`` udaje błąd wysyłki."""

    def __init__(self) -> None:
        self.letters: list[Letter] = []
        self.on = True
        self.fail: Exception | None = None

    async def ready(self, s: Any) -> bool:
        return self.on

    async def prepare(self, s: Any, letter: Letter) -> Any:
        async def deliver() -> None:
            if self.fail is not None:
                raise self.fail
            self.letters.append(letter)

        return deliver


@pytest.fixture
def mailer(container) -> FakeMailer:
    fake = FakeMailer()
    container.guests.mailer = fake
    return fake


@pytest.fixture
async def pid(client, container) -> str:
    return await _setup(client, container, {"kind": "manual"}, INPUTS)


@pytest.fixture
async def service_id(client, pid) -> str:
    return (await _form(client, pid, name="Rezerwacja"))["id"]


def _url(service_id: str, tail: str = "") -> str:
    return f"/api/guests/trigger/{service_id}{tail}"


CATALOG = "/api/guest-catalog"


async def test_catalog_shows_who_created_and_changed(client) -> None:
    group = (await client.post(f"{CATALOG}/groups", json={"name": "Audyt"})).json()
    person = (await client.post(f"{CATALOG}/people", json={"email": "audyt@example.com"})).json()
    assert group["created_by"]["name"] and person["updated_by"] == person["created_by"]

    url = f"{CATALOG}/people/{person['id']}"
    same = (await client.patch(url, json={"groups": []})).json()
    assert same["updated_at"] == person["updated_at"]
    moved = (await client.patch(url, json={"groups": [group["id"]]})).json()
    assert moved["updated_at"] > person["updated_at"]

    listed = (await client.get(f"{CATALOG}/people", params={"q": "audyt@"})).json()["items"][0]
    assert listed["created_by"] == person["created_by"]
    await client.delete(f"{CATALOG}/groups/{group['id']}/members/{person['id']}")
    after = (await client.get(f"{CATALOG}/groups/{group['id']}")).json()
    assert after["updated_at"] > group["updated_at"]


async def _person(client, email: str, **extra: Any) -> str:
    """Gość w katalogu (istniejący albo nowy)."""
    r = await client.post(f"{CATALOG}/people", json={"email": email, **extra})
    if r.status_code == 409:
        found = await client.get(f"{CATALOG}/people", params={"q": email})
        return found.json()["items"][0]["id"]
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _sync(client, service_id: str) -> int:
    added, cursor = 0, {"source": 0, "offset": 0}
    while cursor is not None:
        r = await client.post(_url(service_id, "/sync"), params=cursor)
        assert r.status_code == 200, r.text
        added, cursor = added + r.json()["added"], r.json()["next"]
    return added


async def _access(client, service_id: str, **change: Any) -> Any:
    now = (await client.get(_url(service_id))).json()["access"]
    body = {k: now[k] for k in ("people", "groups", "prefill")} | change
    return await client.put(_url(service_id, "/access"), json=body)


async def _add(client, service_id: str, email: str = "anna@firma.test", **extra: Any) -> dict:
    """Gość z katalogu wskazany przy usłudze: wiersz z kodem."""
    person = await _person(client, email, **({"name": "Anna"} | extra))
    now = (await client.get(_url(service_id))).json()["access"]["people"]
    r = await _access(client, service_id, people=[*now, person])
    assert r.status_code == 200, r.text
    await _sync(client, service_id)
    found = (await client.get(_url(service_id), params={"q": email.lower()})).json()
    return found["items"][0]


async def _login(container, service_id: str, code: str, email: str = "anna@firma.test") -> str:
    async with container.db.sessionmaker() as s:
        token, _ = await container.guests.login(s, "trigger", service_id, email, code, IP)
    return token


async def _who(container, service_id: str, token: str) -> Any:
    async with container.db.sessionmaker() as s:
        return await container.guests.authenticate(s, "trigger", service_id, token)


async def _row(container, guest_id: str) -> Guest:
    async with container.db.sessionmaker() as s:
        row = await s.get(Guest, guest_id)
        assert row is not None
        return row


async def _set(container, guest_id: str, **values: Any) -> None:
    async with container.db.sessionmaker() as s:
        await s.execute(update(Guest).where(Guest.id == guest_id).values(**values))
        await s.commit()


async def _refused(container, service_id: str, code: str, email: str = "anna@firma.test"):
    with pytest.raises(DomainError) as caught:
        await _login(container, service_id, code, email)
    return (caught.value.code, caught.value.message, caught.value.status_code)


# --- właściciel ---------------------------------------------------------------------------------------------


async def test_catalog_guest_has_no_access_until_picked(client, container, service_id):
    person = await _person(client, "Anna@Firma.test", name="Anna")
    assert (
        await client.post(f"{CATALOG}/people", json={"email": "anna@firma.test"})
    ).status_code == 409
    bad = await client.post(f"{CATALOG}/people", json={"email": "nie-adres"})
    assert bad.status_code == 422
    empty = (await client.get(_url(service_id))).json()
    assert empty["total"] == 0 and empty["access"]["people"] == []
    assert (await _access(client, service_id, people=[person])).status_code == 200
    assert await _sync(client, service_id) == 1
    [guest] = (await client.get(_url(service_id))).json()["items"]
    assert guest["email"] == "anna@firma.test" and guest["person_id"] == person
    assert len(guest["code"]) == 9 and guest["code"][4] == "-"
    used = (await client.get(f"{CATALOG}/people/{person}")).json()["used_by"]
    assert [u["subject_id"] for u in used] == [service_id]
    assert (await _access(client, service_id, people=["brak"])).status_code == 422


async def test_group_members_get_in_and_leave_with_the_group(client, container, service_id):
    group = (await client.post(f"{CATALOG}/groups", json={"name": "Dostawcy"})).json()
    out = await client.post(
        f"{CATALOG}/people/import",
        json={
            "text": "Jan Kowalski <jan@firma.test>\nola@firma.test, ola@firma.test\nzle",
            "group_id": group["id"],
        },
    )
    assert out.json() == {"added": 2, "existing": 0, "invalid": ["zle"], "bad": 1}
    listed = (await client.get(f"{CATALOG}/groups")).json()["items"]
    assert [(g["name"], g["count"]) for g in listed] == [("Dostawcy", 2)]
    assert (await _access(client, service_id, groups=[group["id"]])).status_code == 200
    assert await _sync(client, service_id) == 2
    items = (await client.get(_url(service_id), params={"limit": 1, "offset": 1})).json()
    assert items["total"] == 2 and [g["name"] for g in items["items"]] == ["Jan Kowalski"]
    jan = items["items"][0]
    token = await _login(container, service_id, jan["code"], "jan@firma.test")
    url = f"{CATALOG}/groups/{group['id']}/members/{jan['person_id']}"
    assert (await client.delete(url)).status_code == 204
    # dostęp znika od razu, a z listy przy następnym wejściu na ekran
    assert await _who(container, service_id, token) is None
    await _sync(client, service_id)
    left = (await client.get(_url(service_id))).json()["items"]
    assert [g["email"] for g in left] == ["ola@firma.test"]
    assert (await client.delete(f"{CATALOG}/groups/{group['id']}")).status_code == 204
    await _sync(client, service_id)
    assert (await client.get(_url(service_id))).json()["total"] == 0


async def test_disabled_in_catalog_loses_every_service(client, container, pid, service_id):
    other = (await _form(client, pid, name="Druga"))["id"]
    first = await _add(client, service_id)
    second = await _add(client, other)
    assert first["code"] != second["code"]
    token = await _login(container, service_id, first["code"])
    url = f"{CATALOG}/people/{first['person_id']}"
    assert (await client.patch(url, json={"active": False})).status_code == 200
    assert await _who(container, service_id, token) is None
    await _refused(container, other, second["code"])
    [row] = (await client.get(_url(other))).json()["items"]
    assert row["problem"] == "disabled"
    assert (await client.delete(url)).status_code == 204
    assert (await client.get(_url(service_id))).json()["total"] == 0


async def test_changed_address_keeps_one_row_and_a_new_code(client, container, service_id):
    guest = await _add(client, service_id)
    token = await _login(container, service_id, guest["code"])
    url = f"{CATALOG}/people/{guest['person_id']}"
    assert (await client.patch(url, json={"email": "nowa@firma.test"})).status_code == 200
    assert await _who(container, service_id, token) is None
    await _sync(client, service_id)
    [row] = (await client.get(_url(service_id))).json()["items"]
    assert (row["id"], row["email"]) == (guest["id"], "nowa@firma.test")
    await _login(container, service_id, row["code"], "nowa@firma.test")


async def test_catalog_is_read_by_pickers_and_changed_by_managers(client, container):
    from modules.identity.deps import current_user

    def as_user(*permissions: str) -> None:
        who = identity.Principal(
            user_id="u1", username="u1", display_name="U", permissions=frozenset(permissions)
        )
        client._transport.app.dependency_overrides[current_user] = lambda: who

    app = client._transport.app
    try:
        as_user("trigger.manage")
        assert (await client.get(f"{CATALOG}/people")).status_code == 200
        assert (await client.post(f"{CATALOG}/groups", json={"name": "X"})).status_code == 403
        assert (await client.get(f"{CATALOG}/settings")).status_code == 403
        as_user("task.work")
        assert (await client.get(f"{CATALOG}/people")).status_code == 403
    finally:
        app.dependency_overrides.pop(current_user, None)


async def test_only_form_and_page_services_have_guests(client, container):
    hook = await client.post(
        "/api/trigger-services",
        json={"name": "Hak", "kind": "webhook", "event_name": "Coś"},
    )
    r = await client.get(_url(hook.json()["id"]))
    assert r.status_code == 422 and r.json()["error"]["code"] == "guests.not_supported"
    assert (await client.get(_url("brak"))).status_code == 404


async def test_foreign_user_cannot_manage_guests(client, container, service_id):
    stranger = identity.Principal(
        user_id="obcy",
        username="obcy",
        display_name="Obcy",
        permissions=frozenset({"trigger.manage"}),
    )
    async with container.db.sessionmaker() as s:
        with pytest.raises(DomainError):
            await container.guests.subjects.owned(s, stranger, "trigger", service_id)
        nobody = identity.Principal(user_id="n", username="n", display_name="N")
        with pytest.raises(Forbidden):
            await container.guests.subjects.owned(s, nobody, "trigger", service_id)


async def test_settings_change_code_validity(client, container, service_id):
    r = await client.put(f"{CATALOG}/settings", json={"code_hours": 1})
    assert r.status_code == 200
    guest = await _add(client, service_id)
    left = (await _row(container, guest["id"])).code_expires_at - utcnow()
    assert timedelta(minutes=59) < left <= timedelta(hours=1)
    bad = await client.put(f"{CATALOG}/settings", json={"session_hours": 0})
    assert bad.status_code == 422


async def test_deleting_the_service_removes_its_guests(client, container, service_id):
    guest = await _add(client, service_id)
    await _login(container, service_id, guest["code"])
    assert (await client.delete(f"/api/trigger-services/{service_id}")).status_code == 204
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(Guest))) == []
        assert list(await s.scalars(select(GuestSession))) == []


# --- logowanie ----------------------------------------------------------------------------------------------


async def test_code_works_once_and_next_one_appears(client, container, service_id):
    guest = await _add(client, service_id)
    typed = guest["code"].lower().replace("-", " ")
    token = await _login(container, service_id, typed, "  ANNA@firma.test ")
    visitor = await _who(container, service_id, token)
    assert (visitor.email, visitor.name, visitor.id) == ("anna@firma.test", "Anna", guest["id"])
    await _refused(container, service_id, guest["code"])
    after = (await client.get(_url(service_id))).json()["items"][0]
    assert after["code"] and after["code"] != guest["code"]
    assert after["logged_in"] is True and after["last_login_at"]
    await _login(container, service_id, after["code"])


async def test_two_logins_at_once_let_one_in(client, container, service_id):
    guest = await _add(client, service_id)
    results = await asyncio.gather(
        *(_login(container, service_id, guest["code"]) for _ in range(2)),
        return_exceptions=True,
    )
    assert sorted(isinstance(r, str) for r in results) == [False, True], results
    async with container.db.sessionmaker() as s:
        assert len(list(await s.scalars(select(GuestSession)))) == 1


async def test_every_refusal_looks_the_same(client, container, pid, service_id):
    guest = await _add(client, service_id)
    unknown = await _refused(container, service_id, guest["code"], "nikt@firma.test")
    wrong = await _refused(container, service_id, "AAAA-AAAA")
    await _set(container, guest["id"], code_expires_at=utcnow() - timedelta(seconds=1))
    expired = await _refused(container, service_id, guest["code"])
    assert (await client.get(_url(service_id))).json()["items"][0]["code"] is None
    fresh = (await client.post(_url(service_id, f"/{guest['id']}/code"))).json()
    await client.patch(_url(service_id, f"/{guest['id']}"), json={"active": False})
    disabled = await _refused(container, service_id, fresh["code"])
    other = (await _form(client, pid, name="Druga"))["id"]
    await _add(client, other)
    foreign = await _refused(container, other, fresh["code"])
    assert unknown == wrong == expired == disabled == foreign
    assert unknown[2] == 401


async def test_ten_bad_tries_lock_the_guest_for_a_while(client, container, service_id):
    guest = await _add(client, service_id)
    refusal = None
    for _ in range(10):
        refusal = await _refused(container, service_id, "AAAA-AAAA")
    assert await _refused(container, service_id, guest["code"]) == refusal
    row = await _row(container, guest["id"])
    assert row.locked_until and row.locked_until > utcnow() + timedelta(minutes=14)
    async with container.db.sessionmaker() as s:
        actions = [a.action for a in await s.scalars(select(audit.AuditLog))]
    assert "guest.login_locked" in actions
    await _set(container, guest["id"], locked_until=utcnow() - timedelta(seconds=1))
    await _login(container, service_id, guest["code"])


async def test_parallel_guessing_does_not_pass_the_limit(client, container, service_id):
    guest = await _add(client, service_id)
    await asyncio.gather(
        *(_login(container, service_id, "AAAA-AAAA") for _ in range(25)), return_exceptions=True
    )
    row = await _row(container, guest["id"])
    assert row.locked_until is not None and row.failures == 0


async def test_attempts_from_one_address_are_limited(client, container, service_id):
    codes_seen = set()
    for _ in range(31):
        codes_seen.add((await _refused(container, service_id, "AAAA-AAAA", "x@firma.test"))[2])
    assert codes_seen == {401, 429}


async def test_disabled_or_removed_guest_loses_open_session(client, container, pid, service_id):
    guest = await _add(client, service_id)
    token = await _login(container, service_id, guest["code"])
    other = (await _form(client, pid, name="Druga"))["id"]
    assert await _who(container, other, token) is None
    await client.patch(_url(service_id, f"/{guest['id']}"), json={"active": False})
    assert await _who(container, service_id, token) is None
    await client.patch(_url(service_id, f"/{guest['id']}"), json={"active": True})
    assert await _who(container, service_id, token) is None
    code = (await client.get(_url(service_id))).json()["items"][0]["code"]
    token = await _login(container, service_id, code)
    assert (await client.delete(_url(service_id, f"/{guest['id']}"))).status_code == 204
    assert await _who(container, service_id, token) is None


async def test_logout_and_session_time(client, container, service_id):
    guest = await _add(client, service_id)
    first = await _login(container, service_id, guest["code"])
    async with container.db.sessionmaker() as s:
        await container.guests.logout(s, first)
    assert await _who(container, service_id, first) is None
    code = (await client.get(_url(service_id))).json()["items"][0]["code"]
    second = await _login(container, service_id, code)
    r = await client.post(_url(service_id, f"/{guest['id']}/logout"))
    assert r.status_code == 204 and await _who(container, service_id, second) is None
    code = (await client.get(_url(service_id))).json()["items"][0]["code"]
    third = await _login(container, service_id, code)
    async with container.db.sessionmaker() as s:
        await s.execute(update(GuestSession).values(expires_at=utcnow()))
        await s.commit()
    assert await _who(container, service_id, third) is None
    assert await _who(container, service_id, "") is None


async def test_codes_and_tokens_stay_out_of_logs_audit_and_database(
    client, container, service_id, mailer, caplog
):
    caplog.set_level(logging.DEBUG)
    guest = await _add(client, service_id)
    token = await _login(container, service_id, guest["code"])
    mailer.fail = RuntimeError(f"sekret w błędzie {guest['code']}")
    await client.post(_url(service_id, f"/{guest['id']}/send"))
    await container.guests.drain()
    row = await _row(container, guest["id"])
    current = crypto.unseal({crypto.SEALED: row.code_sealed}, f"guest:{row.id}")
    async with container.db.sessionmaker() as s:
        entries = [str(a.data) for a in await s.scalars(select(audit.AuditLog))]
        session = await s.scalar(select(GuestSession))
    secrets = [codes.normalize_code(guest["code"]), guest["code"], current, token]
    stored = f"{entries} {caplog.text} {row.code_hash} {row.send_error} {session.token_hash}"
    assert not [x for x in secrets if x in stored]
    assert row.send_error == "Nie udało się wysłać wiadomości."


# --- wysyłka ------------------------------------------------------------------------------------------------


async def test_request_sends_current_code_once_a_minute_without_telling_who_is_a_guest(
    client, container, service_id, mailer
):
    guest = await _add(client, service_id)
    for email in ("anna@firma.test", "nikt@firma.test", "anna@firma.test"):
        assert container.guests.request_code("trigger", service_id, email, IP) is None
        await container.guests.drain()
    [letter] = mailer.letters
    assert letter.code == guest["code"] and letter.email == "anna@firma.test"
    assert letter.subject.name == "Rezerwacja" and letter.subject.path.startswith("/public/form/")
    state = (await client.get(_url(service_id))).json()["items"][0]
    assert state["send_state"] == "sent" and state["sent_at"]
    soon = await client.post(_url(service_id, f"/{guest['id']}/send"))
    assert soon.status_code == 429
    # po terminie kodu prośba dostaje nowy
    await _set(
        container,
        guest["id"],
        code_expires_at=utcnow() - timedelta(seconds=1),
        send_requested_at=utcnow() - timedelta(minutes=2),
    )
    container.guests.request_code("trigger", service_id, "anna@firma.test", IP)
    await container.guests.drain()
    assert mailer.letters[-1].code != guest["code"]


async def test_failed_send_is_retried_and_then_shown(client, container, service_id, mailer):
    guest = await _add(client, service_id)
    # błąd sprzed wyjścia wiadomości (np. serwer odrzucił), więc wolno ponowić
    mailer.fail = DomainError("mail.refused", "Serwer odrzucił adres.", status_code=502)
    assert (await client.post(_url(service_id, f"/{guest['id']}/send"))).status_code == 202
    await container.guests.drain()
    for tries in (1, 2):
        row = await _row(container, guest["id"])
        assert (row.send_state, row.send_tries) == ("queued", tries)
        assert row.send_due_at > utcnow()
        await _set(container, guest["id"], send_due_at=utcnow())
        await container.guests.send_due()
    state = (await client.get(_url(service_id))).json()["items"][0]
    assert (state["send_state"], state["send_error"]) == ("error", "Serwer odrzucił adres.")


async def test_message_that_may_have_left_is_not_sent_again(client, container, service_id, mailer):
    guest = await _add(client, service_id)
    mailer.fail = DomainError("mail.send_failed", "Zerwane połączenie.", status_code=502)
    await client.post(_url(service_id, f"/{guest['id']}/send"))
    await container.guests.drain()
    assert (await _row(container, guest["id"])).send_state == "error"


async def test_two_senders_send_one_message(client, container, service_id, mailer):
    guest = await _add(client, service_id)
    await _set(container, guest["id"], send_state="queued", send_due_at=utcnow())
    await asyncio.gather(container.guests.send_due(), container.guests.send_due())
    assert len(mailer.letters) == 1


async def test_send_after_login_is_a_switch(client, container, service_id, mailer):
    guest = await _add(client, service_id)
    await _login(container, service_id, guest["code"])
    await container.guests.drain()
    assert mailer.letters == []
    await client.put(f"{CATALOG}/settings", json={"send_after_login": True})
    code = (await client.get(_url(service_id))).json()["items"][0]["code"]
    await _login(container, service_id, code)
    await container.guests.drain()
    [letter] = mailer.letters
    assert letter.code != code


async def test_invitations_go_to_picked_guests(client, container, service_id, mailer):
    ids = {}
    for email in ("a@firma.test", "b@firma.test", "c@firma.test"):
        ids[email] = (await _add(client, service_id, email))["id"]
    invite = _url(service_id, "/invite")
    assert (await client.post(invite, json={})).status_code == 422
    r = await client.post(invite, json={"ids": [ids["a@firma.test"], ids["c@firma.test"]]})
    assert r.status_code == 202 and r.json() == {"queued": 2}
    await container.guests.drain()
    assert sorted(x.email for x in mailer.letters) == ["a@firma.test", "c@firma.test"]
    # do tych samych osób nie częściej niż raz na minutę
    assert (await client.post(invite, json={"all": True})).json() == {"queued": 1}
    await container.guests.drain()


async def test_without_mail_nothing_is_queued(client, container, service_id, mailer):
    mailer.on = False
    guest = await _add(client, service_id)
    r = await client.post(_url(service_id, f"/{guest['id']}/send"))
    assert r.status_code == 422
    container.guests.request_code("trigger", service_id, "anna@firma.test", IP)
    await container.guests.drain()
    assert (await _row(container, guest["id"])).send_state == ""


async def test_system_mail_carries_code_and_link_after_hash(client, container, service_id):
    """Prawdziwe składanie wiadomości z szablonów gościa, bez łączenia z serwerem."""
    guest = await _add(client, service_id)
    sent: list[Any] = []

    async def capture(cfg, policy, message, auth) -> None:
        sent.append(message)

    async with container.db.sessionmaker() as s:
        await mail.save(
            s,
            {
                "host": "127.0.0.1",
                "from_address": "xbpm@firma.test",
                "security": "none",
                "app_url": "http://127.0.0.1:5180",
            },
        )
        await s.commit()
    from modules.mail import service as mail_service

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(mail_service, "deliver", capture)
        await client.post(_url(service_id, f"/{guest['id']}/send"))
        await container.guests.drain()
        # druga wiadomość do tej samej osoby to już sam kod, bez powitania
        await _set(container, guest["id"], send_requested_at=None)
        await client.post(_url(service_id, f"/{guest['id']}/send"))
        await container.guests.drain()
    message, following = sent
    assert message["Subject"].startswith("Zaproszenie:")
    assert following["Subject"].startswith("Twój kod dostępu:")
    text = message.get_body(("plain",)).get_content()
    code = codes.normalize_code(guest["code"])
    assert guest["code"] in text and "Rezerwacja" in message["Subject"]
    assert f"#e=anna%40firma.test&k={code}" in text and "/public/form/" in text


async def test_key_rotation_reseals_codes(client, container, service_id):
    old, new = "stary-klucz-" + "a" * 40, "nowy-klucz-" + "b" * 40
    crypto.configure(old)
    guest = await _add(client, service_id)
    crypto.configure(new, [old])
    async with container.db.sessionmaker() as s:
        assert await reseal(s) == 1
    crypto.configure(new)
    assert (await client.get(_url(service_id))).json()["items"][0]["code"] == guest["code"]


async def test_page_service_guests_get_the_public_link_and_leave_with_the_page(
    client, container, mailer
):
    page = (await _page(client, "Oferta", [{"id": "t", "type": "markdown", "text": "Witaj"}]))["id"]
    made = await client.post(
        "/api/trigger-services",
        json={"name": "Strona oferty", "kind": "page", "config": {"page_id": page}},
    )
    sid = made.json()["id"]
    await _enable(client, page)
    guest = await _add(client, sid)
    await client.post(_url(sid, f"/{guest['id']}/send"))
    await container.guests.drain()
    assert mailer.letters[0].subject.path.startswith("/public/")
    assert (await client.delete(f"/api/pages/{page}")).status_code == 204
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(Guest))) == []


async def test_new_code_from_owner_lifts_the_lock_but_a_request_does_not(
    client, container, service_id, mailer
):
    guest = await _add(client, service_id)
    await _set(
        container,
        guest["id"],
        locked_until=utcnow() + timedelta(minutes=10),
        code_expires_at=utcnow() - timedelta(seconds=1),
    )
    container.guests.request_code("trigger", service_id, "anna@firma.test", IP)
    await container.guests.drain()
    await _refused(container, service_id, mailer.letters[0].code)
    fresh = (await client.post(_url(service_id, f"/{guest['id']}/code"))).json()
    assert fresh["locked_until"] is None
    await _login(container, service_id, fresh["code"])

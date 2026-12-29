# SPDX-License-Identifier: LicenseRef-ABPM
"""Narzędzie agenta ``send_email`` na udawanym serwerze SMTP (zmyślone dane)."""

from __future__ import annotations

from app import mail_tools
from modules import agents, mail
from modules.mcp_gateway import Grant
from tests.smtp_fake import FakeSmtp, running


async def _agent(client, group_on: bool) -> tuple[str, dict]:
    r = await client.post("/api/agents", json={"name": "Poczta", "role": "Sekretarz"})
    agent_id = r.json()["id"]
    skill = await client.post(
        "/api/skills", json={"name": "Poczta", "builtin_tools": ["mail"] if group_on else []}
    )
    assert skill.status_code == 201
    spec = {**r.json()["spec"], "skills": [skill.json()["id"]]}
    assert (await client.put(f"/api/agents/{agent_id}", json=spec)).status_code == 200
    return agent_id, spec


async def test_agent_sends_mail_with_cc_and_bcc(client, container):
    agent_id, spec = await _agent(client, True)
    async with container.db.sessionmaker() as s:
        resolved = await agents.resolve(s, agents.AgentSpec.model_validate(spec))
        assert mail_tools.tools_for(resolved) == ["send_email"]
        await mail.save(
            s,
            {
                "host": "127.0.0.1",
                "port": 1,
                "security": "none",
                "from_address": "xbpm@firma.test",
            },
        )
        await s.commit()
    grant = Grant(
        id="g",
        run_id="r1",
        agent_id=agent_id,
        user_id=None,
        tools=frozenset(),
        builtins=frozenset(),
    )
    async with running(FakeSmtp()) as server:
        async with container.db.sessionmaker() as s:
            await mail.save(s, {"port": server.port})
            await s.commit()
        tool = mail_tools.builtins(container.db.sessionmaker, container.http, container.mail_auth)[
            "send_email"
        ]
        ok = await tool.handler(
            grant,
            {
                "to": ["jan@firma.test"],
                "cc": "ewa@firma.test; jan@firma.test",
                "bcc": ["ola@firma.test"],
                "subject": "Raport",
                "body": "Treść: łódź",
            },
        )
        bad = await tool.handler(grant, {"to": ["nie-adres"], "subject": "X", "body": "Y"})
        empty = await tool.handler(grant, {"to": ["jan@firma.test"], "subject": "", "body": "Y"})
        # poza domeną nadawcy agent nie pisze, także w UDW (dane nie wyjdą na zewnątrz)
        outside = await tool.handler(
            grant,
            {"to": ["jan@firma.test"], "bcc": ["szpieg@zla.example"], "subject": "X", "body": "Y"},
        )
        async with container.db.sessionmaker() as s:
            await mail.save(s, {"agent_domains": "firma.test, partner.example"})
            await s.commit()
        partner = await tool.handler(
            grant, {"to": ["ala@dzial.partner.example"], "subject": "X", "body": "Y"}
        )
    assert outside.startswith("Nie wysłano") and "szpieg@zla.example" in outside
    assert "Wysłano" in partner
    assert "Wysłano" in ok and "3 adresatów" in ok
    assert bad.startswith("Nie wysłano") and "Podaj temat" in empty
    message, _partner_message = server.messages
    assert message["To"] == "jan@firma.test" and message["Cc"] == "ewa@firma.test"
    assert message["Bcc"] is None and "łódź" in message.get_content()


async def test_agent_without_mail_group_is_refused(client, container):
    agent_id, spec = await _agent(client, False)
    async with container.db.sessionmaker() as s:
        resolved = await agents.resolve(s, agents.AgentSpec.model_validate(spec))
    assert mail_tools.tools_for(resolved) == []
    grant = Grant(
        id="g",
        run_id="r2",
        agent_id=agent_id,
        user_id=None,
        tools=frozenset(),
        builtins=frozenset(),
    )
    tool = mail_tools.builtins(container.db.sessionmaker, container.http, container.mail_auth)[
        "send_email"
    ]
    out = await tool.handler(grant, {"to": ["jan@firma.test"], "subject": "A", "body": "B"})
    assert "nie ma włączonego" in out


async def test_agent_mail_gets_frame_and_footer_only_when_switched_on(client, container):
    agent_id, _ = await _agent(client, True)
    grant = Grant(
        id="g",
        run_id="r3",
        agent_id=agent_id,
        user_id=None,
        tools=frozenset(),
        builtins=frozenset(),
    )
    async with running(FakeSmtp()) as server:
        async with container.db.sessionmaker() as s:
            server_config = {"host": "127.0.0.1", "port": server.port, "security": "none"}
            await mail.save(s, {**server_config, "from_address": "xbpm@firma.test"})
            await mail.save_design(s, {"footer": "Firma Testowa"})
            await s.commit()
        tool = container.mcp_builtins["send_email"]
        letter = {"to": ["jan@firma.test"], "subject": "Raport", "body": "Treść"}
        await tool.handler(grant, letter)
        async with container.db.sessionmaker() as s:
            await mail.save_design(s, {"agent_frame": True})
            await s.commit()
        await tool.handler(grant, letter)
    plain, framed = server.messages
    assert plain.get_content_type() == "text/plain" and "Firma Testowa" not in plain.get_content()
    assert framed.get_content_type() == "multipart/alternative"
    assert "Firma Testowa" in framed.get_body(("html",)).get_content()
    assert framed.get_body(("plain",)).get_content().startswith("Treść")

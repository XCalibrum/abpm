# SPDX-License-Identifier: LicenseRef-ABPM
"""Asystent AI pola tekstowego (etap 10, pkt 2): polecenie + tekst + format, odpowiedź bez bloku kodu, łódka na zatoce."""

from __future__ import annotations


async def test_assist_returns_text_in_field_format_and_shows_on_live(
    client, container, agent_reply
):
    seen: list[str] = []

    def reply(prompt: str) -> str:
        seen.append(prompt)
        return "```markdown\n# Cel\n- krótko\n```"

    agent_reply(reply)
    events: list[dict] = []
    hub = container.runs.live
    sub = hub.subscribe(await _admin(client, container))
    original = hub._push

    def capture(target, item):
        if item and item.get("kind", "").startswith("run."):
            events.append(item)
        original(target, item)

    hub._push = capture  # type: ignore[method-assign]
    try:
        r = await client.post(
            "/api/forms/assist-text",
            json={"instruction": "Zrób listę", "text": "cel: krótko", "format": "markdown"},
        )
    finally:
        hub._push = original  # type: ignore[method-assign]
        hub.unsubscribe(sub)
    assert r.status_code == 200, r.text
    assert r.json() == {"text": "# Cel\n- krótko"}
    assert "Zrób listę" in seen[0] and "cel: krótko" in seen[0]
    kinds = [e["kind"] for e in events]
    assert kinds[:2] == ["run.queued", "run.started"] and kinds[-1] == "run.finished"
    assert {e["agent_id"] for e in events} == {"assistant"}
    assert events[-1]["status"] == "succeeded"


async def test_assist_empty_answer_is_readable_error(client, agent_reply):
    agent_reply(lambda p: "")
    r = await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert r.status_code == 422
    assert "AI nie zwróciła tekstu" in r.json()["error"]["message"]


async def test_assist_uses_model_from_settings(client, agent_reply):
    fake = agent_reply(lambda p: "ok")
    await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert fake.specs[-1].model == "haiku"  # bez wyboru: Claude CLI haiku
    put = await client.put("/api/settings/runtime.assist_model", json={"value": "opus"})
    assert put.status_code == 200, put.text
    await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert fake.specs[-1].model == "opus"
    await client.put("/api/settings/runtime.assist_model", json={"value": ""})
    await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    assert fake.specs[-1].model == "sonnet"  # pusty model: domyślny model wykonawcy
    await client.put("/api/settings/runtime.assist_model", json={"value": "haiku"})
    await client.put("/api/settings/runtime.assist_runtime", json={"value": "copilot-cli"})
    await client.put("/api/settings/runtime.copilot_default_model", json={"value": "gpt-5"})
    await client.post("/api/forms/assist-text", json={"instruction": "Popraw", "text": "x"})
    # alias Claude u innego wykonawcy: domyślny model Copilota
    assert fake.specs[-1].model == "gpt-5"


async def _admin(client, container):
    from modules import identity

    await client.get("/api/agents")
    async with container.db.sessionmaker() as s:
        return await identity.resolve_principal(s)


async def test_assist_context_goes_to_prompt_as_background(client, agent_reply):
    seen: list[str] = []

    def reply(prompt: str) -> str:
        seen.append(prompt)
        return "- gdy trzeba policzyć"

    agent_reply(reply)
    r = await client.post(
        "/api/forms/assist-text",
        json={
            "instruction": "Zaproponuj wskazówkę",
            "text": "",
            "format": "markdown",
            "context": "# Księgowy\n## Cel\nLiczy faktury",
        },
    )
    assert r.status_code == 200, r.text
    assert "Liczy faktury" in seen[0] and seen[0].index("Liczy faktury") < seen[0].index(
        "Polecenie:"
    )

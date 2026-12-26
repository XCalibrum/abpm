# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import json

import pytest

from app.core.errors import DomainError
from app.wiring import merge_builtins
from modules import builder, identity, mcp_gateway
from modules.agents import ResolvedAgentSpec
from modules.builder.helpers import actor_for


def rpc(method, params=None):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


async def _headers(container, builtins, user_id=None):
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s, tools=[], builtins=builtins, run_id="run-1", agent_id="agent-1", user_id=user_id
        )
        await s.commit()
    return {"Authorization": f"Bearer {token}"}


def test_tools_for_is_opt_in():
    assert builder.tools_for(ResolvedAgentSpec(name="Zwykły")) == []
    assert builder.tools_for(ResolvedAgentSpec(name="Budowniczy", builder=["agents"]))[0] == (
        "builder_get_schema"
    )


async def test_schema_tool_visible_only_with_grant(client, container):
    none = await _headers(container, [])
    listed = (await client.post("/api/mcp", json=rpc("tools/list"), headers=none)).json()
    assert listed["result"]["tools"] == []
    denied = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "builder_get_schema", "arguments": {"kind": "agent"}}),
            headers=none,
        )
    ).json()
    assert "error" in denied

    h = await _headers(container, ["builder_get_schema"])
    names = [
        t["name"]
        for t in (await client.post("/api/mcp", json=rpc("tools/list"), headers=h)).json()[
            "result"
        ]["tools"]
    ]
    assert names == ["builder_get_schema"]
    for kind in builder.SCHEMA_KINDS:
        r = (
            await client.post(
                "/api/mcp",
                json=rpc("tools/call", {"name": "builder_get_schema", "arguments": {"kind": kind}}),
                headers=h,
            )
        ).json()["result"]
        assert r["isError"] is False
        assert json.loads(r["content"][0]["text"])["schema"]["properties"]
    bad = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": "builder_get_schema", "arguments": {"kind": "x"}}),
            headers=h,
        )
    ).json()["result"]
    assert bad["isError"] is True


async def test_actor_for_requires_human_with_permission(client, container):
    async with container.db.sessionmaker() as s:
        admin = await identity.resolve_principal(s)
        executor = identity.User(username="wykonawca", display_name="Wykonawca")
        s.add(executor)
        await s.flush()
        s.add(identity.UserRole(user_id=executor.id, role="executor"))
        await s.commit()
        grant = lambda uid: mcp_gateway.Grant(  # noqa: E731
            "g", "r", "a", uid, frozenset(), frozenset()
        )
        ok = await actor_for(s, grant(admin.user_id), identity.Permission.SERVICE_MANAGE)
        assert ok.user_id == admin.user_id
        for uid in (executor.id, None):
            with pytest.raises(DomainError) as exc:
                await actor_for(s, grant(uid), identity.Permission.SERVICE_MANAGE)
            assert exc.value.code == "builder.forbidden"


def test_builtin_name_collision_fails_at_startup():
    tool = mcp_gateway.BuiltinTool("x", "x", {"type": "object"}, lambda g, a: None)  # type: ignore[arg-type, return-value]
    with pytest.raises(RuntimeError):
        merge_builtins({"x": tool}, {"x": tool})


READ_NAMES = {
    "services": {"builder_list_credentials", "builder_list_services", "builder_get_service"},
    "skills": {"builder_list_skills", "builder_get_skill", "builder_list_local_commands"},
    "agents": {"builder_list_agents", "builder_get_agent"},
    "processes": {"builder_list_processes", "builder_get_process"},
}
SECRET = "sk-live-SUPER-SECRET-123"
OPENAPI = {
    "openapi": "3.0.0",
    "info": {"title": "NBP"},
    "servers": [{"url": "https://api.nbp.example/api"}],
    "paths": {
        "/rates/{table}": {
            "get": {
                "operationId": "getRates",
                "parameters": [{"name": "table", "in": "path", "required": True}],
            }
        }
    },
}


def test_tools_for_adds_read_tools_per_scope():
    for scope, names in READ_NAMES.items():
        got = set(builder.tools_for(ResolvedAgentSpec(name="Bud", builder=[scope])))
        assert names | {"builder_get_schema"} <= got


async def _call(client, headers, name, **arguments):
    r = (
        await client.post(
            "/api/mcp",
            json=rpc("tools/call", {"name": name, "arguments": arguments}),
            headers=headers,
        )
    ).json()["result"]
    return r["isError"], r["content"][0]["text"]


async def test_read_tools_return_resources_without_secrets(client, container):
    cred = (
        await client.post(
            "/api/credentials",
            json={
                "name": "NBP klucz",
                "kind": "api_key",
                "secret": {"value": SECRET},
                "meta": {"location": "header", "name": "X-Api-Key"},
            },
        )
    ).json()
    resp = await client.post(
        "/api/services",
        json={"source": {"text": json.dumps(OPENAPI)}, "credential_id": cred["id"]},
    )
    assert resp.status_code == 201, resp.text
    svc = resp.json()
    agent = (
        await client.post(
            "/api/agents",
            json={"name": "Analityk", "role": "R", "avatar": {"color": "teal", "variant": 2}},
        )
    ).json()
    proc = (await client.post("/api/processes", json={"name": "Kursy"})).json()
    skill = (
        await client.post("/api/skills", json={"name": "Raport", "instructions": "Pisz krótko"})
    ).json()

    async with container.db.sessionmaker() as s:
        admin = await identity.resolve_principal(s)
    everything = [n for names in READ_NAMES.values() for n in names]
    async with container.db.sessionmaker() as s:
        token = await mcp_gateway.issue(
            s, tools=[], builtins=everything, run_id="r", agent_id="a", user_id=admin.user_id
        )
        await s.commit()
    h = {"Authorization": f"Bearer {token}"}

    seen = []
    for name, args in [
        ("builder_list_credentials", {}),
        ("builder_list_services", {}),
        ("builder_get_service", {"id": svc["id"]}),
        ("builder_list_skills", {}),
        ("builder_get_skill", {"id": skill["id"]}),
        ("builder_list_local_commands", {}),
        ("builder_list_agents", {}),
        ("builder_get_agent", {"id": agent["id"]}),
        ("builder_list_processes", {}),
        ("builder_get_process", {"id": proc["id"]}),
    ]:
        is_error, text = await _call(client, h, name, **args)
        assert not is_error, (name, text)
        assert SECRET not in text
        seen.append(text)
    listing = json.loads(seen[0])
    assert listing["items"] == [{"id": cred["id"], "name": "NBP klucz", "kind": "api_key"}]
    assert json.loads(seen[1])["items"][0]["auth_id"] == cred["id"]
    assert json.loads(seen[2])["operations"][0]["name"] == "get_rates"
    assert json.loads(seen[9])["ready"] is False

    # paginacja: limit jest obcinany do 50, zly typ to blad dla agenta
    assert not (await _call(client, h, "builder_list_agents", limit=9999))[0]
    assert (await _call(client, h, "builder_list_agents", limit="x"))[0]
    assert (await _call(client, h, "builder_get_agent", id="nie-ma"))[0]


async def test_read_tools_need_human_with_permission(client, container):
    async with container.db.sessionmaker() as s:
        executor = identity.User(username="wykonawca2", display_name="Wykonawca")
        s.add(executor)
        await s.flush()
        s.add(identity.UserRole(user_id=executor.id, role="executor"))
        token = await mcp_gateway.issue(
            s,
            tools=[],
            builtins=["builder_list_agents"],
            run_id="r",
            agent_id="a",
            user_id=executor.id,
        )
        await s.commit()
    is_error, text = await _call(
        client, {"Authorization": f"Bearer {token}"}, "builder_list_agents"
    )
    assert is_error and "agent.manage" in text


def test_agent_schema_explains_when_to_pick_openai_runtime():
    from modules.builder.schemas import schema_for

    text = json.dumps(schema_for("agent"), ensure_ascii=False)
    assert "openai-compatible" in text and "OpenHands" in text


def test_schemas_explain_option_keys_and_openai_builtin_tools():
    from modules.builder.schemas import schema_for

    form = json.dumps(schema_for("form"), ensure_ascii=False)
    assert "duzy_klient" in form and "stały po zapisaniu" in form
    agent = json.dumps(schema_for("agent"), ensure_ascii=False)
    assert "builtin_tools" in agent and "odrzucane" in agent
    from modules.agents import SkillIn

    assert "bez web" in json.dumps(SkillIn.model_json_schema(), ensure_ascii=False)


def test_process_schema_explains_reachable_sources():
    from modules.builder.schemas import schema_for

    text = json.dumps(schema_for("process"), ensure_ascii=False)
    assert "source_unreachable" in text and "pola obiektu zapisanego krokiem object_save" in text
    assert "result_update" in text and "result_missing" in text


def test_process_schema_explains_result_with_proof():
    from modules.builder.schemas import schema_for

    schema = schema_for("process")
    text = json.dumps(schema, ensure_ascii=False)
    assert "Krok task z proof=true" in text and "Procesu nie zatrzymuje" in text
    assert '"proof"' in text  # pole jest w schemacie, nie tylko w opisie


def test_operation_schema_explains_param_label():
    from modules.builder.schemas import schema_for

    text = json.dumps(schema_for("service_operation"), ensure_ascii=False)
    assert "Etykieta dla ludzi" in text


def test_skill_schema_explains_abpm_data():
    from modules.agents import SkillIn

    text = json.dumps(SkillIn.model_json_schema(), ensure_ascii=False)
    assert "abpm_data" in text and "objects_search" in text


async def test_list_tools_filter_agents_and_processes(client, container):
    """Te same filtry, co na ekranach Agenci i Procesy."""
    await client.post("/api/agents", json={"name": "Ala", "model": "opus"})
    await client.post("/api/agents", json={"name": "Ola"})
    await client.post("/api/processes", json={"name": "Obieg"})
    async with container.db.sessionmaker() as s:
        admin = await identity.resolve_principal(s)
    h = await _headers(
        container, ["builder_list_agents", "builder_list_processes"], user_id=admin.user_id
    )

    async def names(tool: str, **args) -> list[str]:
        is_error, text = await _call(client, h, tool, **args)
        assert not is_error, text
        return [i["name"] for i in json.loads(text)["items"]]

    assert await names("builder_list_agents", model="opus") == ["Ala"]
    assert await names("builder_list_agents", model="@default", has_sub_agents=False) == ["Ola"]
    assert await names("builder_list_processes", trigger="manual", human_tasks=False) == ["Obieg"]
    assert await names("builder_list_processes", published=True) == []
    assert (await _call(client, h, "builder_list_processes", human_tasks="tak"))[0]

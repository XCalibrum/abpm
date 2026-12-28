# SPDX-License-Identifier: LicenseRef-ABPM
"""Przepływ OAuth z PKCE, API v1 i ustawienia API zewnętrznego."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from modules.audit.models import AuditLog
from modules.engine import ProcessRun
from modules.external_api import oauth
from modules.external_api.models import ExtGrant
from modules.external_api.tests.helpers import (
    DESKTOP,
    REDIRECT,
    auth_body,
    bearer,
    code_for,
    enable,
    exchange,
    login,
    process,
    query_of,
)
from modules.identity.models import User
from modules.runtime import RunOutcome, RunSpec, RuntimeEvent


class Echo:
    """Atrapa wykonawcy: agent odpowiada tekstem, który dostał w poleceniu."""

    name = "echo"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def run(self, spec: RunSpec, on_event, cancel) -> RunOutcome:  # type: ignore[no-untyped-def]
        if spec.prompt.startswith("Napisz po polsku jedno krótkie zdanie"):
            return RunOutcome("succeeded", 0, result={"result": "Streszczenie"})
        self.prompts.append(spec.prompt)
        await on_event(RuntimeEvent("session", {"session_id": spec.session_id}))
        return RunOutcome("succeeded", 0, result={"result": "Gotowa odpowiedź"})


@pytest.fixture
def echo(container) -> Echo:
    fake = Echo()
    container.runs.runtime = fake
    return fake


async def test_disabled_api_looks_missing(client):
    assert (await client.get("/.well-known/oauth-authorization-server")).status_code == 404
    assert (await client.post("/api/ext/oauth/token", data={})).status_code == 404
    assert (await client.post("/api/ext/oauth/request", json=auth_body())).status_code == 404
    assert (await client.get("/api/ext/v1/processes")).status_code == 404


async def test_metadata_points_to_consent_page_and_token_endpoint(client):
    await enable(client, **{"external_api.web_url": "https://xbpm.example.com"})
    meta = (await client.get("/.well-known/oauth-authorization-server")).json()
    assert meta["authorization_endpoint"] == "https://xbpm.example.com/oauth/authorize"
    assert meta["token_endpoint"].endswith("/api/ext/oauth/token")
    assert meta["code_challenge_methods_supported"] == ["S256"]
    assert meta["token_endpoint_auth_methods_supported"][0] == "none"


async def test_consent_request_describes_client_and_scopes(client):
    await enable(client)
    info = (await client.post("/api/ext/oauth/request", json=auth_body())).json()
    assert info["client"] == {"id": DESKTOP, "name": "XBPM na pulpicie"}
    assert [s["key"] for s in info["scopes"]] == ["processes.read", "runs.start", "runs.read"]
    assert info["redirect_host"] == "127.0.0.1:53111"


async def test_full_flow_lists_channel_processes_and_starts_run(client, container, echo):
    await enable(client)
    shown = await process(
        client,
        "Odpowiedz z wiedzy",
        [{"kind": "desktop", "input_key": "tekst", "show_result": True}],
    )
    await process(client, "Tylko w poczcie", [{"kind": "mail"}])
    await process(client, "Bez kanału", [])
    tokens = await login(client)
    assert tokens["token_type"] == "Bearer" and tokens["expires_in"] == 900
    assert tokens["refresh_token"].startswith("xr_")
    listed = (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).json()["items"]
    assert [p["name"] for p in listed] == ["Odpowiedz z wiedzy"]
    assert listed[0]["show_result"] is True and listed[0]["input_key"] == "tekst"
    assert listed[0]["inputs"][0]["key"] == "tekst"

    r = await client.post(
        "/api/ext/v1/runs",
        json={"process_id": shown, "text": "Kiedy powstała firma?"},
        headers=bearer(tokens),
    )
    assert r.status_code == 201, r.text
    run_id = r.json()["id"]
    assert r.json()["url"].endswith(f"/runs/{run_id}")
    await container.engine.wait(run_id)
    run = (await client.get(f"/api/ext/v1/runs/{run_id}", headers=bearer(tokens))).json()
    assert run["status"] == "succeeded" and run["result"] == "Gotowa odpowiedź"
    assert "Kiedy powstała firma?" in echo.prompts[0]
    # wynik wraca wprost do aplikacji: agent oddaje sam wynik, bez podsumowania (start w XBPM bez tej prośby)
    assert "Oddaj sam wynik" in echo.prompts[0]
    own = await client.post(
        "/api/process-runs", json={"process_id": shown, "values": {"tekst": "Pytanie w XBPM"}}
    )
    assert own.status_code == 201, own.text
    await container.engine.wait(own.json()["id"])
    assert "Pytanie w XBPM" in echo.prompts[1] and "Oddaj sam wynik" not in echo.prompts[1]
    # w XBPM widać, że przebieg przyszedł z aplikacji
    detail = (await client.get(f"/api/process-runs/{run_id}")).json()
    assert detail["source"] == {"kind": "app", "label": "XBPM na pulpicie"}
    recent = (await client.get("/api/ext/v1/runs", headers=bearer(tokens))).json()["items"]
    assert recent[0]["id"] == own.json()["id"] and recent[1]["id"] == run_id
    async with container.db.sessionmaker() as s:
        actions = set(await s.scalars(select(AuditLog.action)))
    assert {"ext.consent", "ext.run_start"} <= actions


async def test_mail_parts_go_to_mapped_inputs(client, container, echo):
    await enable(client)
    pid = await process(client, "Odpowiedz na list", [{"kind": "mail", "mail": {"body": "tekst"}}])
    addin = {"client_id": "xbpm-outlook", "redirect_uri": "https://addin.example.com/auth"}
    await enable(client, **{"external_api.redirects.xbpm-outlook": addin["redirect_uri"]})
    tokens = (await exchange(client, await code_for(client, **addin), **addin)).json()
    r = await client.post(
        "/api/ext/v1/runs",
        json={
            "process_id": pid,
            "mail": {"subject": "Faktura", "body": "Proszę o korektę", "sender": "a@b.example"},
        },
        headers=bearer(tokens),
    )
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    prompt = echo.prompts[0]
    assert "Proszę o korektę" in prompt and "Temat: Faktura" in prompt
    async with container.db.sessionmaker() as s:
        started = await s.get(ProcessRun, r.json()["id"])
    assert started.state["taint"]["_params"]["sources"][0]["kind"] == "mail"


async def test_refresh_rotates_and_reused_old_token_ends_grant(client):
    await enable(client)
    first = await login(client)
    data = {"grant_type": "refresh_token", "client_id": DESKTOP}
    second = await client.post(
        "/api/ext/oauth/token", data={**data, "refresh_token": first["refresh_token"]}
    )
    assert second.status_code == 200
    assert second.json()["refresh_token"] != first["refresh_token"]
    reused = await client.post(
        "/api/ext/oauth/token", data={**data, "refresh_token": first["refresh_token"]}
    )
    assert reused.status_code == 400 and reused.json() == {"error": "invalid_grant"}
    # po wykryciu wycieku nowy token też już nie działa
    after = await client.post(
        "/api/ext/oauth/token", data={**data, "refresh_token": second.json()["refresh_token"]}
    )
    assert after.status_code == 400
    me = await client.get("/api/ext/v1/me", headers=bearer(second.json()))
    assert me.status_code == 401


async def test_connected_apps_list_and_revoke(client):
    await enable(client)
    tokens = await login(client)
    items = (await client.get("/api/ext/grants")).json()["items"]
    assert [i["name"] for i in items] == ["XBPM na pulpicie"]
    assert (await client.get("/api/ext/v1/me", headers=bearer(tokens))).status_code == 200
    assert (await client.delete(f"/api/ext/grants/{items[0]['id']}")).status_code == 204
    assert (await client.get("/api/ext/v1/me", headers=bearer(tokens))).status_code == 401
    assert (await client.get("/api/ext/grants")).json()["items"] == []


async def test_app_logout_revokes_refresh_token(client, container):
    await enable(client)
    tokens = await login(client)
    r = await client.post(
        "/api/ext/oauth/revoke", data={"client_id": DESKTOP, "token": tokens["refresh_token"]}
    )
    assert r.status_code == 200
    async with container.db.sessionmaker() as s:
        assert list(await s.scalars(select(ExtGrant))) == []
    unknown = await client.post("/api/ext/oauth/revoke", data={"client_id": DESKTOP, "token": "x"})
    assert unknown.status_code == 200


async def test_password_change_and_disabled_account_end_access(client, container):
    await enable(client)
    tokens = await login(client)
    async with container.db.sessionmaker() as s:
        user = await s.scalar(select(User))
        assert user is not None
        user.password_hash = "inny-skrot"
        await s.commit()
    assert (await client.get("/api/ext/v1/me", headers=bearer(tokens))).status_code == 401
    refreshed = await client.post(
        "/api/ext/oauth/token",
        data={
            "grant_type": "refresh_token",
            "client_id": DESKTOP,
            "refresh_token": tokens["refresh_token"],
        },
    )
    assert refreshed.status_code == 400


async def test_request_errors_return_to_app_or_stay_on_page(client):
    await enable(client)
    for over, error in (
        ({"code_challenge_method": "plain"}, "invalid_request"),
        ({"code_challenge": "krotki"}, "invalid_request"),
        ({"scope": "processes.read admin"}, "invalid_scope"),
        ({"response_type": "token"}, "unsupported_response_type"),
        ({"approve": False}, "access_denied"),
    ):
        r = await client.post("/api/ext/oauth/authorize", json=auth_body(**over))
        assert query_of(r.json()["redirect"])["error"] == error, over
    no_state = await client.post("/api/ext/oauth/authorize", json=auth_body(state=""))
    assert query_of(no_state.json()["redirect"])["error"] == "invalid_request"
    for over in (
        {"redirect_uri": "http://localhost:53111/callback"},
        {"redirect_uri": "http://127.0.0.1/callback"},
        {"redirect_uri": "http://127.0.0.1:53111/inny"},
        {"redirect_uri": "https://evil.example.com/callback"},
        {"client_id": "obca-apka"},
    ):
        r = await client.post("/api/ext/oauth/authorize", json=auth_body(**over))
        assert r.status_code == 400 and r.json()["error"]["code"] == "ext.bad_client", over


async def test_pkce_verifier_and_redirect_must_match(client):
    await enable(client)
    code = await code_for(client)
    bad = await exchange(client, code, code_verifier="z" * 50)
    assert bad.status_code == 400 and bad.json() == {"error": "invalid_grant"}
    code = await code_for(client)
    moved = await exchange(client, code, redirect_uri="http://127.0.0.1:9999/callback")
    assert moved.status_code == 400
    unknown = await exchange(client, code, client_id="obca-apka")
    assert unknown.status_code == 401 and unknown.json() == {"error": "invalid_client"}
    other = await client.post(
        "/api/ext/oauth/token", data={"grant_type": "password", "client_id": DESKTOP}
    )
    assert other.json() == {"error": "unsupported_grant_type"}


async def test_token_response_is_not_cached(client):
    await enable(client)
    r = await exchange(client, await code_for(client))
    assert r.headers["cache-control"] == "no-store"
    assert "set-cookie" not in r.headers


async def test_cors_only_for_listed_origins(client):
    await enable(client, **{"external_api.cors_origins": "https://outlook.example.com"})
    ok = await client.options(
        "/api/ext/v1/processes",
        headers={
            "Origin": "https://outlook.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert ok.headers["access-control-allow-origin"] == "https://outlook.example.com"
    assert "access-control-allow-credentials" not in ok.headers
    evil = await client.options(
        "/api/ext/v1/processes",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in evil.headers
    tokens = await login(client)
    r = await client.get(
        "/api/ext/v1/me", headers={**bearer(tokens), "Origin": "https://outlook.example.com"}
    )
    assert r.headers["access-control-allow-origin"] == "https://outlook.example.com"
    meta = await client.get(
        "/.well-known/oauth-authorization-server",
        headers={"Origin": "https://outlook.example.com"},
    )
    assert meta.headers["access-control-allow-origin"] == "https://outlook.example.com"


async def test_events_stream_ends_with_result(client, container, echo):
    await enable(client)
    pid = await process(client, "Strumień", [{"kind": "desktop", "input_key": "tekst"}])
    tokens = await login(client)
    run = (
        await client.post(
            "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
        )
    ).json()
    await container.engine.wait(run["id"])
    async with client.stream(
        "GET", f"/api/ext/v1/runs/{run['id']}/events", headers=bearer(tokens)
    ) as r:
        body = (await r.aread()).decode()
    assert r.headers["content-type"].startswith("text/event-stream")
    assert "event: done" in body and "Gotowa odpowiedź" in body


async def test_openapi_describes_v1(client):
    await enable(client)
    doc = (await client.get("/api/ext/v1/openapi.json")).json()
    assert "/v1/processes" in doc["paths"] and "/v1/runs" in doc["paths"]
    assert (
        "processes.read"
        in doc["components"]["securitySchemes"]["xbpm"]["flows"]["authorizationCode"]["scopes"]
    )


async def test_channel_with_unknown_input_is_an_issue(client):
    pid = (await client.post("/api/processes", json={"name": "Zły kanał"})).json()["id"]
    r = await client.put(
        f"/api/processes/{pid}",
        json={"name": "Zły kanał", "channels": [{"kind": "desktop", "input_key": "brak"}]},
    )
    assert any(i["code"] == "processes.channel_param" for i in r.json()["issues"])
    twice = await client.put(
        f"/api/processes/{pid}",
        json={"name": "Zły kanał", "channels": [{"kind": "desktop"}, {"kind": "desktop"}]},
    )
    assert twice.status_code == 422


async def test_disabled_channel_switch_hides_processes_from_app(client):
    await enable(client)
    pid = await process(client, "Odpowiedz z wiedzy", [{"kind": "desktop", "input_key": "tekst"}])
    tokens = await login(client)
    listed = (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).json()["items"]
    assert [p["name"] for p in listed] == ["Odpowiedz z wiedzy"]
    assert (
        await client.put("/api/settings/external_api.channels.desktop", json={"value": False})
    ).status_code == 200
    assert (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).json()["items"] == []
    r = await client.post(
        "/api/ext/v1/runs", json={"process_id": pid, "text": "x"}, headers=bearer(tokens)
    )
    assert r.status_code == 404
    # po włączeniu integracji proces wraca do aplikacji
    assert (
        await client.put("/api/settings/external_api.channels.desktop", json={"value": True})
    ).status_code == 200
    listed = (await client.get("/api/ext/v1/processes", headers=bearer(tokens))).json()["items"]
    assert [p["name"] for p in listed] == ["Odpowiedz z wiedzy"]


async def test_redirect_for_desktop_is_exact_loopback(client):
    await enable(client)
    assert (await code_for(client, redirect_uri=REDIRECT.replace("53111", "8"))) != ""


async def test_token_accepts_client_in_basic_header_and_ignores_secret(client):
    """Salesforce (Auth Provider) może wysłać klienta w nagłówku Basic, zawsze z jakimś sekretem."""
    import base64

    from modules.external_api.tests.helpers import code_for

    await enable(client)
    code = await code_for(client)
    basic = base64.b64encode(f"{DESKTOP}:dowolny-sekret".encode()).decode()
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": "http://127.0.0.1:53111/callback",
        "code_verifier": "weryfikator-pkce-" + "x" * 40,
        "client_secret": "dowolny-sekret",
    }
    r = await client.post(
        "/api/ext/oauth/token", data=data, headers={"Authorization": f"Basic {basic}"}
    )
    assert r.status_code == 200, r.text
    bad = await client.post(
        "/api/ext/oauth/token",
        data={"grant_type": "refresh_token", "refresh_token": r.json()["refresh_token"]},
        headers={"Authorization": "Basic !!!"},
    )
    assert bad.status_code == 401 and bad.json() == {"error": "invalid_client"}


async def test_long_state_from_salesforce_comes_back_unchanged(client):
    """Auth Provider Salesforce wysyła ``state`` dłuższy niż 500 znaków."""
    await enable(client)
    state = "CAAAAaKNPhol" + "Ab-_9z" * 130
    assert await code_for(client, state=state)
    too_long = await client.post("/api/ext/oauth/request", json=auth_body(state="x" * 2049))
    assert too_long.status_code == 422


async def test_open_tasks_for_notifications_with_link_to_task(client, container):
    """Aplikacja na pulpicie odpytuje otwarte zadania osoby (też przez most) i otwiera zadanie w XBPM."""
    from modules import human
    from modules.identity import resolve_principal

    await enable(
        client,
        **{
            "external_api.web_url": "https://xbpm.example.com",
            "triggers.bridge_enabled": True,
            "external_api.bridge": True,
        },
    )
    async with container.db.sessionmaker() as s:
        me = await resolve_principal(s)
        task = await human.create(
            s, owner_id=me.user_id, run_id="r1", step_id="ok", kind="approval", title="Zatwierdź"
        )
        done = await human.create(
            s, owner_id=me.user_id, run_id="r2", step_id="ok", kind="approval", title="Stare"
        )
        done.status = "done"
        await s.commit()
    tokens = await login(client, scope="processes.read runs.read tasks.read")
    for path in ("/api/ext/v1/tasks", "/api/bridge/ext/v1/tasks"):
        r = await client.get(path, headers=bearer(tokens))
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        assert [t["id"] for t in items] == [task.id]
        assert items[0]["title"] == "Zatwierdź" and items[0]["kind"] == "approval"
        assert items[0]["url"] == f"https://xbpm.example.com/tasks?task={task.id}"
    # zgoda sprzed powiadomień (bez zakresu) dostaje 403 z prośbą o ponowne logowanie
    old = await login(client)
    r = await client.get("/api/ext/v1/tasks", headers=bearer(old))
    assert r.status_code == 403 and r.json()["error"]["code"] == "ext.scope"


async def test_admin_sees_and_revokes_user_grants(client):
    await enable(client)
    tokens = await login(client)
    uid = (await client.get("/api/me")).json()["id"]
    items = (await client.get(f"/api/ext/users/{uid}/grants")).json()["items"]
    assert [i["client_id"] for i in items] == [DESKTOP]
    assert (await client.delete(f"/api/ext/users/{uid}/grants/{items[0]['id']}")).status_code == 204
    assert (await client.delete(f"/api/ext/users/{uid}/grants/{items[0]['id']}")).status_code == 404
    assert (await client.get("/api/ext/v1/me", headers=bearer(tokens))).status_code == 401
    log = (await client.get("/api/audit?action=ext.revoke")).status_code
    assert log in (200, 404)


async def test_salesforce_parallel_refresh_keeps_consent_only_briefly(client, monkeypatch):
    addin = {"client_id": "xbpm-salesforce", "redirect_uri": "https://sf.example.com/callback"}
    await enable(client, **{"external_api.redirects.xbpm-salesforce": addin["redirect_uri"]})
    first = (await exchange(client, await code_for(client, **addin), **addin)).json()

    async def refresh(token: str):
        data = {
            "grant_type": "refresh_token",
            "client_id": addin["client_id"],
            "refresh_token": token,
        }
        return await client.post("/api/ext/oauth/token", data=data)

    second = await refresh(first["refresh_token"])
    assert second.status_code == 200
    late = await refresh(first["refresh_token"])
    assert late.status_code == 400 and "refresh_token" not in late.json()
    third = await refresh(second.json()["refresh_token"])
    assert third.status_code == 200
    # po oknie tolerancji stary token znów znaczy wyciek i zgoda przepada
    monkeypatch.setattr(oauth, "RACE_GRACE", timedelta())
    assert (await refresh(second.json()["refresh_token"])).status_code == 400
    assert (await refresh(third.json()["refresh_token"])).status_code == 400

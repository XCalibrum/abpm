# SPDX-License-Identifier: LicenseRef-ABPM
"""Wspólne kroki testów API zewnętrznego: włączenie, zgoda, wymiana kodu, proces z kanałem."""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlsplit

from modules.external_api.oauth import s256

VERIFIER = "weryfikator-pkce-" + "x" * 40
CHALLENGE = s256(VERIFIER)
DESKTOP = "xbpm-desktop"
REDIRECT = "http://127.0.0.1:53111/callback"


async def enable(client, **extra: Any) -> None:
    for key, value in {"external_api.enabled": True, **extra}.items():
        r = await client.put(f"/api/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text


def auth_body(**over: Any) -> dict[str, Any]:
    return {
        "client_id": DESKTOP,
        "redirect_uri": REDIRECT,
        "response_type": "code",
        "scope": "processes.read runs.start runs.read",
        "state": "stan-123",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "approve": True,
        **over,
    }


def query_of(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


async def code_for(client, **over: Any) -> str:
    r = await client.post("/api/ext/oauth/authorize", json=auth_body(**over))
    assert r.status_code == 200, r.text
    q = query_of(r.json()["redirect"])
    assert q["state"] == over.get("state", "stan-123")
    return q["code"]


async def exchange(client, code: str, **over: Any):
    data = {
        "grant_type": "authorization_code",
        "client_id": DESKTOP,
        "code": code,
        "redirect_uri": REDIRECT,
        "code_verifier": VERIFIER,
        **over,
    }
    return await client.post("/api/ext/oauth/token", data=data)


async def login(client, **over: Any) -> dict[str, Any]:
    """Pełny przepływ: zgoda i wymiana kodu. Zwraca odpowiedź punktu tokenu."""
    r = await exchange(client, await code_for(client, **over))
    assert r.status_code == 200, r.text
    return dict(r.json())


def bearer(tokens: dict[str, Any]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def agent(client, name: str = "Pomocnik") -> str:
    r = await client.post("/api/agents", json={"name": name, "role": name})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def process(
    client, name: str, channels: list[dict[str, Any]], agent_id: str | None = None
) -> str:
    """Opublikowany proces z jednym zadaniem agenta i parametrem „Tekst”."""
    agent_id = agent_id or await agent(client, f"Agent {name}")
    pid = (await client.post("/api/processes", json={"name": name})).json()["id"]
    spec = {
        "name": name,
        "pools": [{"id": "a", "agent_id": agent_id}],
        "steps": [
            {"id": "odp", "pool": "a", "kind": "task", "title": "Odpowiedź"},
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [{"id": "e1", "source": "odp", "target": "end"}],
        "start": "odp",
        "inputs": {"sections": [{"fields": [{"key": "tekst", "label": "Tekst"}]}]},
        "channels": channels,
    }
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200, r.text
    assert r.json()["ready"], r.json()["issues"]
    assert (await client.post(f"/api/processes/{pid}/publish", json={})).status_code == 200
    return str(pid)

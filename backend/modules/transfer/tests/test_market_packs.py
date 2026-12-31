# SPDX-License-Identifier: LicenseRef-ABPM
"""Paczki Free MarketPlace: każda importuje się w całości do świeżej instalacji i nie niesie sekretów.

`MARKET_WRITE=1` zapisuje pliki do `docs/marketplace/<adres>/pack.json` (to one idą do rejestru licencji).
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.errors import DomainError
from modules import local_commands
from modules.transfer.tests.market import (
    atlassian,
    desktop,
    dev,
    nbp,
    salesforce,
    tour,
    xbpm_agent,
)

ROOT = Path(__file__).resolve().parents[4]
PACKS: dict[str, Any] = {
    dev.SLUG: dev,
    nbp.SLUG: nbp,
    atlassian.SLUG: atlassian,
    xbpm_agent.SLUG: xbpm_agent,
    desktop.SLUG: desktop,
    salesforce.DATA_SLUG: SimpleNamespace(build=salesforce.build_data),
    salesforce.DEV_SLUG: SimpleNamespace(build=salesforce.build_dev),
}
GUIDES: dict[str, Any] = {
    tour.SLUG_PL: lambda: tour.build("pl"),
    tour.SLUG_EN: lambda: tour.build("en"),
}


@pytest.fixture
def repo_dir(tmp_path_factory) -> Path:
    """Osobny katalog, który XBPM może udostępnić (nie leży w katalogu danych próby i go nie zawiera)."""
    return tmp_path_factory.mktemp("repo")


def _real_dirs(file: dict[str, Any], folder: Path) -> dict[str, Any]:
    """Wzorcowa ścieżka katalogu w paczce (np. `C:\\sciezka\\...`) nie jest bezwzględna na każdym systemie, więc
    w próbie import dostaje prawdziwy katalog, tak jak zrobiłaby to osoba wpisująca własną ścieżkę."""
    for item in file["items"]:
        body = item["file"]
        if item["kind"] == "knowledge" and body.get("kind") == "dir":
            body["value"] = str(folder)
    return file


async def _import(client, file: dict[str, Any]):
    """Import paczki. Gdy w tle akurat zapisuje silnik, SQLite odpowiada 503 (cały import wycofany), więc ponawiamy."""
    for _ in range(5):
        done = await client.post("/api/transfer/packages/import", json=file)
        if done.status_code != 503:
            break
        await asyncio.sleep(0.5)
    return done


def _texts(value: Any):
    if isinstance(value, dict):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _texts(item)
    elif isinstance(value, str):
        yield value


@pytest.mark.parametrize("slug", sorted(PACKS))
async def test_pack_imports_completely_and_is_clean(client, slug, repo_dir):
    file = PACKS[slug].build()
    if os.environ.get("MARKET_WRITE"):
        target = ROOT / "docs" / "marketplace" / slug
        target.mkdir(parents=True, exist_ok=True)
        (target / "pack.json").write_text(
            json.dumps(file, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    file = _real_dirs(file, repo_dir)  # po zapisie: ścieżka próby nie może trafić do repozytorium
    text = json.dumps(file, ensure_ascii=False)
    assert "—" not in text and "sk-" not in text and "ghp_" not in text
    inspected = await client.post("/api/transfer/packages/inspect", json=file)
    assert inspected.status_code == 200, inspected.text
    assert inspected.json()["missing"] == []

    done = await _import(client, file)
    assert done.status_code == 201, done.text
    results = done.json()["results"]
    failed = [r for r in results if r["status"] != "created"]
    assert not failed, failed
    assert len(results) == len(file["items"])

    for process in (await client.get("/api/processes")).json()["items"]:
        full = (await client.get(f"/api/processes/{process['id']}")).json()
        assert full.get("ready", True) and not full.get("issues"), (process["name"], full)
        assert full.get("published_version"), process["name"]
    guides = (await client.get("/api/guides")).json()["items"]
    assert guides, "przewodnik nie powstał"
    for g in guides:
        detail = (await client.get(f"/api/guides/{g['id']}")).json()
        assert all(st.get("title") for st in detail["steps"])
        unresolved = [
            st["title"]
            for st in detail["steps"]
            if st["kind"] in ("verify", "talk") and not (st.get("item_id") or st.get("agent_id"))
        ]
        assert not unresolved, unresolved

    again = await client.post("/api/transfer/packages/import", json=file)
    assert {r["status"] for r in again.json()["results"]} == {"skipped"}


async def _run_dev(
    client, container, agent_reply, example: str, folder: Path
) -> tuple[list[str], dict]:
    reply = agent_reply(
        lambda prompt: "Zrobione. Gałąź feature/DEMO-12, MR: https://github.com/x/y/pull/1"
    )
    imported = await _import(client, _real_dirs(dev.build(), folder))
    assert imported.status_code == 201, imported.text
    assert all(r["status"] == "created" for r in imported.json()["results"]), imported.json()
    for cred in (await client.get("/api/credentials")).json()["items"]:
        secret = (
            {"username": "a@b.pl", "password": "x"} if cred["kind"] == "basic" else {"token": "x"}
        )
        done = await client.put(f"/api/credentials/{cred['id']}/secret", json={"secret": secret})
        assert done.status_code in (200, 204), done.text
    service = (await client.get("/api/services")).json()["items"][0]
    detail = (await client.get(f"/api/services/{service['id']}")).json()
    saved = await client.patch(
        f"/api/services/{service['id']}",
        json={
            "settings": {**detail["settings"], "mock": True, "mock_active": {"next_issue": example}}
        },
    )
    assert saved.status_code == 200, saved.text
    process = (await client.get("/api/processes")).json()["items"][0]
    run = await client.post("/api/process-runs", json={"process_id": process["id"], "input": ""})
    assert run.status_code == 201, run.text
    await container.engine.wait(run.json()["id"])
    state = (await client.get(f"/api/process-runs/{run.json()['id']}")).json()
    return reply.prompts, state


async def test_dev_process_stops_cheaply_when_jira_has_nothing(
    client, container, agent_reply, repo_dir
):
    prompts, state = await _run_dev(client, container, agent_reply, "Brak zgłoszeń", repo_dir)
    assert state["status"] == "succeeded", state
    assert prompts == []  # agent (tokeny) nie ruszył
    done = {s["step_id"] for s in state["steps"] if s["status"] == "done"}
    assert "brak" in done and "praca" not in done


async def test_dev_process_hands_issue_to_agent_and_records_result(
    client, container, agent_reply, repo_dir
):
    prompts, state = await _run_dev(client, container, agent_reply, "Jest zgłoszenie", repo_dir)
    assert state["status"] == "succeeded", state
    assert len(prompts) == 1 and "DEMO-12" in prompts[0]
    objects = (await client.get("/api/objects")).json()["items"]
    records = (await client.get(f"/api/objects/{objects[0]['id']}/records")).json()["items"]
    [record] = records
    assert record["data"]["klucz_jiry"] == "DEMO-12"
    assert record["data"]["status"] == "gotowe" and "pull/1" in record["data"]["opis_pracy"]


async def test_nbp_process_feeds_table_data_and_address_to_the_agent(
    client, container, agent_reply
):
    reply = agent_reply(
        lambda prompt: "| Kod | Waluta | Kurs |\n| USD | dolar | 3,6123 |\nWysłano na a@b.pl"
    )
    imported = await _import(client, nbp.build())
    assert imported.status_code == 201 and all(
        r["status"] == "created" for r in imported.json()["results"]
    )
    service = (await client.get("/api/services")).json()["items"][0]
    detail = (await client.get(f"/api/services/{service['id']}")).json()
    saved = await client.patch(
        f"/api/services/{service['id']}", json={"settings": {**detail["settings"], "mock": True}}
    )
    assert saved.status_code == 200, saved.text
    process = (await client.get("/api/processes")).json()["items"][0]
    run = await client.post(
        "/api/process-runs",
        json={"process_id": process["id"], "values": {"adres_email": "a@b.pl"}},
    )
    assert run.status_code == 201, run.text
    await container.engine.wait(run.json()["id"])
    state = (await client.get(f"/api/process-runs/{run.json()['id']}")).json()
    assert state["status"] == "succeeded", state
    [prompt] = reply.prompts
    assert "USD" in prompt and "3.6123" in prompt and "a@b.pl" in prompt
    assert (
        "mail" in " ".join(str(t) for spec in reply.specs for t in spec.__dict__.values()).lower()
    )


async def test_jira_confluence_skill_carries_every_operation_as_a_tool(client):
    imported = await _import(client, atlassian.build())
    assert imported.status_code == 201, imported.text
    [listed] = (await client.get("/api/skills")).json()["items"]
    skill = (await client.get(f"/api/skills/{listed['id']}")).json()
    wanted = len(atlassian.JIRA_OPERATIONS) + len(atlassian.CONF_OPERATIONS)
    assert len(skill["tools"]) == wanted
    services = {s["name"]: s["id"] for s in (await client.get("/api/services")).json()["items"]}
    assert {t["service_id"] for t in skill["tools"]} == set(services.values())


async def test_desktop_processes_keep_their_channel_after_import(client):
    imported = await _import(client, desktop.build())
    assert imported.status_code == 201, imported.text
    names = set()
    for process in (await client.get("/api/processes")).json()["items"]:
        full = (await client.get(f"/api/processes/{process['id']}")).json()
        spec = full.get("spec") or full.get("draft") or full
        [channel] = spec["channels"]
        assert channel == {
            "kind": "desktop",
            "input_key": "tekst",
            "show_result": True,
            "mail": channel["mail"],
        }
        names.add(process["name"])
    assert names == {desktop.ANSWER, desktop.ENGLISH}


def _write(slug: str, file: dict[str, Any]) -> None:
    if os.environ.get("MARKET_WRITE"):
        target = ROOT / "docs" / "marketplace" / slug
        target.mkdir(parents=True, exist_ok=True)
        (target / "pack.json").write_text(
            json.dumps(file, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


@pytest.mark.parametrize("slug", sorted(GUIDES))
async def test_guide_item_imports_with_every_step_and_route(client, slug):
    file = GUIDES[slug]()
    _write(slug, file)
    assert "—" not in json.dumps(file, ensure_ascii=False)
    made = await client.post("/api/guides/import", json={"file": file})
    assert made.status_code == 201, made.text
    assert made.json()["unresolved"] == []
    detail = made.json()["guide"]
    assert len(detail["steps"]) == len(tour.SCREENS) + 1
    routes = [s["route"] for s in detail["steps"] if s.get("route")]
    assert routes == [row[0] for row in tour.SCREENS]


async def test_salesforce_data_tools_only_read_and_login_is_salesforce_pkce(client):
    imported = await _import(client, salesforce.build_data())
    assert imported.status_code == 201, imported.text
    assert all(o["method"] == "GET" and o["read_only"] for o in salesforce.OPERATIONS.values())
    [service] = (await client.get("/api/services")).json()["items"]
    detail = (await client.get(f"/api/services/{service['id']}")).json()
    assert len(detail["operations"]) == len(salesforce.OPERATIONS)
    # rejestr MarketPlace odrzuca pola `token_url` i `authorization_url` jako sekret, więc paczka nie ma poświadczenia
    assert (await client.get("/api/credentials")).json()["items"] == []


def _command(command_id: str) -> local_commands.CommandSpec:
    [file] = [c["file"] for c in salesforce.COMMANDS if c["name"] == command_id]
    return local_commands.parse({k: v for k, v in file.items() if k not in ("format", "refs")})


async def test_salesforce_dev_pack_imports_commands_and_guards_deploy(client):
    imported = await _import(client, salesforce.build_dev())
    assert imported.status_code == 201, imported.text
    listed = {c["id"] for c in (await client.get("/api/local-commands")).json()["items"]}
    assert listed == {c["name"] for c in salesforce.COMMANDS}

    deploy = _command("sf_deploy")
    for bad in ({"path": "force-app", "org": "prod"}, {"path": "force-app/../x", "org": "sbx_a"}):
        with pytest.raises(DomainError):
            local_commands.build_argv(deploy, bad)
    argv = local_commands.build_argv(deploy, {"path": "force-app", "org": "sbx_dev"})
    assert argv[:3] == ["project", "deploy", "start"] and "RunLocalTests" in argv
    retrieve = _command("sf_retrieve")
    wanted = {"metadata": "ApexClass:Konto_Obsluga", "org": "sbx_dev"}
    assert "ApexClass:Konto_Obsluga" in local_commands.build_argv(retrieve, wanted)
    with pytest.raises(DomainError):
        local_commands.build_argv(retrieve, {**wanted, "metadata": "ApexClass:x y"})

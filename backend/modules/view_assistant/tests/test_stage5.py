# SPDX-License-Identifier: LicenseRef-ABPM
"""Etap 5: usunięcie, przeniesienie i kopia pozycji list z folderami."""

from typing import Any

import pytest
from sqlalchemy import select

from app.core.errors import DomainError
from app.core.taint import foreign
from modules import identity, runtime
from modules.view_assistant import elements
from modules.view_assistant.tests.test_view_assistant import TAB, World


async def _agent(world: World, name: str, **more: Any) -> str:
    r = await world.client.post("/api/agents", json={"name": name, **more})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _listed(world: World, path: str = "/agents") -> dict[str, dict[str, Any]]:
    return {a["name"]: a for a in (await world.client.get(f"/api{path}?limit=100")).json()["items"]}


def _process(name: str, agent_id: str) -> dict[str, Any]:
    return {
        "name": name,
        "pools": [{"id": "p", "agent_id": agent_id}],
        "steps": [{"id": "a", "kind": "task", "title": "Krok", "pool": "p"}],
    }


async def _use_in_process(world: World, name: str, agent_id: str) -> None:
    r = await world.client.post("/api/processes", json={"name": name})
    assert r.status_code == 201, r.text
    r = await world.client.put(f"/api/processes/{r.json()['id']}", json=_process(name, agent_id))
    assert r.status_code == 200, r.text


def _screen(
    items: list[tuple[str, str]],
    path: str = "/agents",
    folders: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    params = []
    if folders is not None:
        options = [{"value": "", "label": "Agenci"}]
        options += [{"value": v, "label": label} for v, label in folders]
        params.append(
            {
                "key": "folder",
                "label": "Folder",
                "type": "choice",
                "value": "",
                "options": options,
            }
        )
    return {
        "kind": "list",
        "path": path,
        "title": "Agenci",
        "state": {
            "params": params,
            "total": len(items),
            "items": [{"id": i, "name": n} for i, n in items],
            "open": f"{path}/{{id}}",
        },
    }


async def _panel(world: World) -> dict[str, Any]:
    url = f"/api/view-assistant/conversations/{world.conv}/actions?tab={TAB}"
    return (await world.client.get(url)).json()


async def test_delete_copy_and_move_on_the_list(world: World) -> None:
    old = await _agent(world, "Stary")
    model = await _agent(world, "Wzór")
    folder = await world.client.post("/api/folders", json={"name": "Archiwum", "scope": "agents"})
    fid = folder.json()["id"]
    run = await world.say(
        _screen([(old, "Stary"), (model, "Wzór")], folders=[(fid, "Archiwum")]),
    )
    seen = await world.call(run, "view_get")
    assert seen["elements"] == {"delete": True, "move": True, "duplicate": True}
    assert {"view_save", "view_delete"} <= set(seen["actions"])

    assert (await world.call(run, "view_delete", items=[{"id": old}]))["done"] == ["Stary"]
    assert (await world.call(run, "view_save", id=model, folder="archiwum"))["done"] == ["Wzór"]
    copied = await world.call(run, "view_save", id=model, duplicate=True)
    assert copied["copies"] == [n for n in await _listed(world) if n.startswith("Wzór (")]
    found = await _listed(world)
    assert "Stary" not in found and found["Wzór"]["folder_id"] == fid and len(found) == 3
    changes = (await _panel(world))["changes"]
    assert sorted(c["op"] for c in changes) == ["delete", "duplicate", "move"]
    assert {c["status"] for c in changes} == {"final"}
    # bez cofania także przez API
    r = await world.client.post(f"/api/view-assistant/actions/{changes[0]['id']}/undo")
    assert r.status_code == 409

    await world.call(run, "view_save", id=model, folder="")
    assert (await _listed(world))["Wzór"]["folder_id"] is None
    with pytest.raises(DomainError, match="folderu"):
        await world.call(run, "view_save", id=model, folder="Nie ma")
    with pytest.raises(DomainError, match="bieżącej stronie"):
        await world.call(run, "view_delete", items=[{"id": world.agent}])
    with pytest.raises(DomainError, match="albo `duplicate`"):
        await world.call(run, "view_save", id=model)


async def test_element_in_use_stays_and_nothing_else_is_deleted(world: World) -> None:
    free = await _agent(world, "Wolny")
    busy = await _agent(world, "Zajęty")
    await _use_in_process(world, "Obsługa zgłoszeń", busy)
    run = await world.say(_screen([(free, "Wolny"), (busy, "Zajęty")]))
    with pytest.raises(DomainError, match="Obsługa zgłoszeń"):
        await world.call(run, "view_delete", items=[{"id": free}, {"id": busy}])
    assert {"Wolny", "Zajęty"} <= set(await _listed(world))


async def test_skill_in_use_is_refused_by_its_own_endpoint(world: World) -> None:
    skills = await _listed(world, "/skills")
    used = skills["Ekran"]["id"]
    screen = _screen([(used, "Ekran")], "/config/skills")
    run = await world.say(screen)
    with pytest.raises(DomainError, match="używany"):
        await world.call(run, "view_delete", items=[{"id": used}])
    with pytest.raises(DomainError, match="powielić"):
        await world.call(run, "view_save", id=used, duplicate=True)


async def test_only_the_list_of_the_message_and_only_with_rights(world: World) -> None:
    victim = await _agent(world, "Cel")
    run = await world.say()  # wiadomość z listy rekordów
    async with world.container.db.sessionmaker() as s:
        msg = await s.scalar(select(elements.ViewMessage))
        msg.screen = {**_screen([(victim, "Cel")])}
        await s.commit()
    with pytest.raises(DomainError, match="z której"):
        await world.call(run, "view_delete", items=[{"id": victim}])

    async with world.container.db.sessionmaker() as s:
        user = identity.User(username="wykonawca", display_name="Wykonawca")
        s.add(user)
        await s.flush()
        s.add(identity.UserRole(user_id=user.id, role="executor"))
        uid = user.id
        await s.commit()
    app = world.container.app_ref[0]
    done, problem = await elements.perform(
        app, uid, elements.KINDS["/agents"], elements.DELETE, [{"id": victim, "title": "Cel"}]
    )
    assert not done and problem.startswith("„Cel”")
    assert "Cel" in await _listed(world)


async def test_after_outside_content_the_button_decides(world: World) -> None:
    first = await _agent(world, "Pierwszy")
    second = await _agent(world, "Drugi")
    screen = _screen([(first, "Pierwszy"), (second, "Drugi")])

    async def asked_to(run: str, name: str, **args: Any) -> dict[str, Any]:
        async with world.container.db.sessionmaker() as s:
            await runtime.provenance.worsen(s, run, foreign("web", "example"))
            await s.commit()
        out = await world.call(run, name, **args)
        assert out["status"].startswith("NIE wykonane"), out
        return (await _panel(world))["confirms"][-1]

    run = await world.say(screen)
    ask = await asked_to(run, "view_delete", items=[{"id": first}])
    assert ask["op"] == "element" and ask["action"] == "delete" and ask["items"] == ["Pierwszy"]
    assert "Pierwszy" in await _listed(world)
    url = f"/api/view-assistant/actions/{ask['id']}/confirm"
    done = await world.client.post(url, json={"accept": True})
    assert done.json()["status"] == "done", done.text
    assert "Pierwszy" not in await _listed(world)
    assert [c["title"] for c in (await _panel(world))["changes"]] == ["Pierwszy"]
    assert (await world.client.post(url, json={"accept": True})).status_code == 409

    # między pytaniem a kliknięciem element zaczął być używany
    ask = await asked_to(await world.say(screen), "view_delete", items=[{"id": second}])
    await _use_in_process(world, "Nowy proces", second)
    r = await world.client.post(
        f"/api/view-assistant/actions/{ask['id']}/confirm", json={"accept": True}
    )
    assert r.json()["status"] == "conflict" and "Nowy proces" in r.json()["message"]
    assert "Drugi" in await _listed(world)

# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

from sqlalchemy import select

from modules.audit import AuditLog
from modules.processes import ProcessSpec, Trigger, validate


def test_legacy_loop_check_is_preserved_when_loading_process() -> None:
    spec = ProcessSpec.model_validate(
        {
            "name": "Pętla",
            "pools": [{"id": "system", "system": True}],
            "steps": [
                {"id": "petla", "pool": "system", "kind": "loop", "title": "Pętla"},
                {
                    "id": "koniec",
                    "pool": "system",
                    "kind": "loop_end",
                    "title": "Koniec pętli",
                    "loop_of": "petla",
                    "loop_check": {"source": "field:odpowiedz", "op": "eq", "value": "dobrze"},
                },
            ],
        }
    )
    end = next(step for step in spec.steps if step.kind == "loop_end")
    assert end.loop_check is not None


async def _agent(client, name: str) -> str:
    r = await client.post(
        "/api/agents", json={"name": name, "role": name, "description": f"Opis: {name}"}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _three_agents(ba: str, dev: str, rev: str) -> dict:
    """Wyjście Fazy 3 (definicja): BA (może dopytać człowieka) → developer (wynik akceptuje
    człowiek) → przegląd (zwrot do developera) → bramka → koniec."""
    return {
        "name": "Wytwarzanie",
        "description": "Od wymagań do kodu",
        "pools": [
            {"id": "ba", "agent_id": ba},
            {"id": "dev", "agent_id": dev, "name": "Zespół dev"},
            {"id": "rev", "agent_id": rev},
        ],
        "steps": [
            {
                "id": "analyze",
                "pool": "ba",
                "kind": "task",
                "title": "Analiza",
                "instructions": "Opisz wymagania",
                "ask_human": True,
            },
            {
                "id": "code",
                "pool": "dev",
                "kind": "task",
                "title": "Kod",
                "instructions": "Napisz kod",
                "approval": True,
            },
            {
                "id": "review",
                "pool": "rev",
                "kind": "task",
                "title": "Przegląd",
                "instructions": "Czy kod spełnia wymagania?",
            },
            {
                "id": "gate",
                "pool": "rev",
                "kind": "gate",
                "title": "Wdrożyć?",
                "instructions": "Czy człowiek zgodził się wdrożyć?",
            },
            {"id": "end", "pool": "rev", "kind": "end", "title": "Koniec"},
        ],
        "edges": [
            {"id": "e1", "source": "analyze", "target": "code"},
            {"id": "e2", "source": "code", "target": "review"},
            {"id": "e3", "source": "review", "target": "gate"},
            {"id": "e4", "source": "review", "target": "code", "kind": "rework"},
            {"id": "e6", "source": "gate", "target": "end", "condition": "zgoda"},
            {"id": "e7", "source": "gate", "target": "analyze"},
        ],
        "start": "analyze",
    }


async def test_process_with_three_agents_review_and_human_options_is_ready(client, container):
    ids = [await _agent(client, n) for n in ("Analityk", "Developer", "Recenzent")]
    r = await client.post("/api/processes", json={"name": "Wytwarzanie"})
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["version"] == 0 and created["published_version"] is None and not created["ready"]
    assert [i["code"] for i in created["issues"]] == ["processes.empty"]

    r = await client.put(f"/api/processes/{created['id']}", json=_three_agents(*ids))
    assert r.status_code == 200, r.text
    proc = r.json()
    assert proc["issues"] == [] and proc["ready"] and proc["version"] == 0
    assert proc["step_count"] == 4
    pools = {p["id"]: p for p in proc["pools"]}
    assert (
        pools["ba"]["name"] == "Analityk"
        and pools["ba"]["description"] == "Opis: Analityk"
        and pools["ba"]["avatar"]["color"]
    )
    assert pools["dev"]["name"] == "Zespół dev" and "kind" not in pools["dev"]
    steps = {s["id"]: s for s in proc["spec"]["steps"]}
    assert (steps["analyze"]["ask_human"], steps["analyze"]["approval"]) == (True, False)
    assert (steps["code"]["ask_human"], steps["code"]["approval"]) == (False, True)

    # zapis szkicu nie tworzy wersji; wersję tworzy dopiero publikacja
    r = await client.put(f"/api/processes/{created['id']}", json=_three_agents(*ids))
    assert r.json()["version"] == 0 and r.json()["has_unpublished_changes"]
    assert (await client.get(f"/api/processes/{created['id']}/versions")).json()["items"] == []
    r = await client.post(f"/api/processes/{created['id']}/publish", json={"note": "pierwsza"})
    assert r.status_code == 200, r.text
    assert r.json()["published_version"] == 1 and not r.json()["has_unpublished_changes"]
    items = (await client.get("/api/processes")).json()["items"]
    assert [(p["name"], p["ready"]) for p in items] == [("Wytwarzanie", True)]
    versions = (await client.get(f"/api/processes/{created['id']}/versions")).json()["items"]
    assert [(v["version"], v["note"]) for v in versions] == [(1, "pierwsza")]

    async with container.db.sessionmaker() as s:
        actions = list(
            await s.scalars(select(AuditLog.action).where(AuditLog.target_type == "process"))
        )
    assert actions == ["process.create", "process.update", "process.publish"]


async def test_removed_agent_blocks_run_but_keeps_definition(client):
    ids = [await _agent(client, n) for n in ("Analityk", "Developer", "Recenzent")]
    pid = (await client.post("/api/processes", json={"name": "P"})).json()["id"]
    await client.put(f"/api/processes/{pid}", json={**_three_agents(*ids), "name": "P"})
    assert (await client.delete(f"/api/agents/{ids[1]}")).status_code == 204
    proc = (await client.get(f"/api/processes/{pid}")).json()
    assert not proc["ready"]
    assert [(i["code"], i["path"]) for i in proc["issues"]] == [
        ("processes.agent_missing", "pools.1.agent_id")
    ]
    assert next(p for p in proc["pools"] if p["id"] == "dev")["missing"]


async def test_name_conflict_duplicate_and_delete(client):
    a = (await client.post("/api/processes", json={"name": "Obsługa"})).json()
    r = await client.post("/api/processes", json={"name": "obsługa"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "processes.exists"
    copy = (await client.post(f"/api/processes/{a['id']}/duplicate")).json()
    copy2 = (await client.post(f"/api/processes/{a['id']}/duplicate")).json()
    assert (copy["name"], copy2["name"]) == ("Obsługa (kopia)", "Obsługa (kopia) 2")
    assert (await client.delete(f"/api/processes/{a['id']}")).status_code == 204
    assert (await client.get(f"/api/processes/{a['id']}")).status_code == 404


async def test_structure_errors_are_rejected(client):
    pid = (await client.post("/api/processes", json={"name": "P"})).json()["id"]
    bad = [
        {"name": "P", "pools": [{"id": "a"}]},  # pool bez agenta
        {
            "name": "P",
            "pools": [{"id": "h", "kind": "human", "agent_id": "x"}],
        },  # nie ma poola człowieka
        {"name": "P", "pools": [{"id": "h", "agent_id": "x"}, {"id": "h", "agent_id": "y"}]},
        {"name": "P", "steps": [{"id": "s", "pool": "h", "kind": "question", "title": "x"}]},
        {"name": "P", "steps": [{"id": "S1", "pool": "h", "kind": "task", "title": "x"}]},
        {"name": "P", "steps": [{"id": "s", "pool": "h", "kind": "sleep", "title": "x"}]},
    ]
    for body in bad:
        r = await client.put(f"/api/processes/{pid}", json=body)
        assert r.status_code == 422, body


def _spec(steps, edges, start="a", pools=None) -> ProcessSpec:
    return ProcessSpec.model_validate(
        {
            "name": "T",
            "pools": pools or [{"id": "ag", "agent_id": "x"}],
            "steps": [
                {"pool": "ag", "title": s["id"].upper(), "instructions": "zrób", **s} for s in steps
            ],
            "edges": [
                {
                    "id": f"e{i}",
                    **dict(zip(("source", "target"), e[:2], strict=True)),
                    **(e[2] if len(e) > 2 else {}),
                }
                for i, e in enumerate(edges)
            ],
            "start": start,
        }
    )


def _codes(spec: ProcessSpec) -> list[str]:
    return [i.code.removeprefix("processes.") for i in validate(spec)]


def test_read_only_form_field_entered_by_human_is_a_problem():
    """Formularz tylko do odczytu: pole „Wpisze człowiek” to problem, stary zapis wczytuje się bez zmian."""
    form = {
        "read_only": True,
        "sections": [
            {
                "fields": [
                    {"label": "Uwagi", "type": "text"},
                    {"label": "Kwota", "type": "text", "source": "step", "step": "a"},
                    {"label": "Ocena", "type": "text", "ai": True},
                ]
            }
        ],
    }
    spec = _spec(
        [
            {"id": "a", "kind": "task"},
            {"id": "r", "kind": "review", "form": form},
            {"id": "z", "kind": "end"},
        ],
        [("a", "r"), ("r", "z")],
    )
    assert spec.steps[1].form.all_fields()[0].source == "manual"
    found = [i for i in validate(spec) if i.code == "processes.read_only_source"]
    assert len(found) == 1
    assert "Uwagi" in found[0].message and found[0].path == "steps.1.form"
    form["read_only"] = False
    editable = _spec(
        [
            {"id": "a", "kind": "task"},
            {"id": "r", "kind": "review", "form": form},
            {"id": "z", "kind": "end"},
        ],
        [("a", "r"), ("r", "z")],
    )
    assert "read_only_source" not in _codes(editable)


def test_old_spec_without_error_handling_loads_as_default():
    spec = ProcessSpec.model_validate({"name": "Stary", "steps": [], "edges": []})
    assert spec.error_handling == "default" and spec.error_process_id is None
    step = {"id": "czytaj", "pool": "system", "kind": "object_read", "title": "Czytaj"}
    legacy = ProcessSpec.model_validate(
        {
            "name": "Filtr",
            "steps": [
                {
                    **step,
                    "record_filters": [
                        {"field": "a", "op": "eq", "value": 1},
                        {"field": "b", "value": "x", "group": 2},
                        {"field": "c", "value": "y", "group": 2},
                    ],
                }
            ],
        }
    )
    assert legacy.steps[0].record_filters.model_dump() == {
        "op": "and",
        "items": [
            {"field": "a", "op": "eq", "value": 1},
            {
                "op": "or",
                "items": [
                    {"field": "b", "op": "eq", "value": "x"},
                    {"field": "c", "op": "eq", "value": "y"},
                ],
            },
        ],
    }
    bad = ProcessSpec.model_validate({"name": "X", "error_handling": "process"})
    assert "processes.error_process_missing" in {i.code for i in validate(bad)}


def test_validation_start_end_and_paths():
    assert _codes(_spec([{"id": "a", "kind": "task"}], [], start=None)) == [
        "no_start",
        "no_end",
        "no_next",
    ]
    assert _codes(_spec([{"id": "a", "kind": "end"}], [])) == ["start_is_end"]
    ok = [{"id": "a", "kind": "task"}, {"id": "z", "kind": "end"}]
    assert _codes(_spec(ok, [("a", "z")])) == []
    # krok, do którego nic nie prowadzi, i pętla bez wyjścia
    loop = [*ok, {"id": "b", "kind": "task"}, {"id": "c", "kind": "task"}]
    assert _codes(_spec(loop, [("a", "z"), ("b", "c"), ("c", "b")])) == [
        "unreachable",
        "unreachable",
    ]
    assert _codes(_spec(loop, [("a", "b"), ("b", "c"), ("c", "b")])) == [
        "no_exit",  # a
        "unreachable",  # z
        "no_exit",  # b
        "no_exit",  # c
    ]


def test_validation_loop_needs_exit():
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "b", "kind": "task"},
        {"id": "z", "kind": "end"},
    ]
    issues = validate(_spec(steps, [("a", "b"), ("b", "a")]))
    assert {(i.code, i.params.get("step")) for i in issues} == {
        ("processes.no_exit", "a"),
        ("processes.no_exit", "b"),
        ("processes.unreachable", "z"),
    }
    # pętla z wyjściem przez bramkę jest poprawna
    steps.append({"id": "g", "kind": "gate"})
    edges = [("a", "b"), ("b", "g"), ("g", "z", {"condition": "gotowe"}), ("g", "a")]
    assert validate(_spec(steps, edges)) == []


def test_validation_rejected_path_and_single_next():
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "r", "kind": "task", "approval": True},
        {"id": "z", "kind": "end"},
        {"id": "g", "kind": "gate", "instructions": "?"},
    ]
    base = [("a", "r"), ("r", "z"), ("g", "z"), ("g", "a", {"condition": "x"})]
    # zadanie: droga „gdy odrzucone” opcjonalna, do tyłu albo do przodu
    assert "no_rework" not in _codes(_spec(steps, base))
    assert _codes(_spec(steps, [*base, ("r", "a", {"kind": "rework"})])) == ["unreachable"]
    # najwyżej jedna droga „gdy odrzucone”; z bramki nie ma; kilka dróg dalej tylko z bramki
    assert _codes(
        _spec(
            steps,
            [
                *base,
                ("a", "z"),
                ("r", "a", {"kind": "rework"}),
                ("r", "z", {"kind": "rework"}),
                ("g", "r", {"kind": "rework"}),
            ],
        )
    ) == ["rework_source", "many_next", "many_rework", "unreachable"]


def test_validation_gate_branches_and_conditions():
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "g", "kind": "gate"},
        {"id": "b", "kind": "task"},
        {"id": "z", "kind": "end"},
    ]
    base = [("a", "g"), ("b", "z")]
    assert _codes(_spec(steps, [*base, ("g", "z")])) == ["gate_branches", "unreachable"]
    assert _codes(_spec(steps, [*base, ("g", "z"), ("g", "b")])) == ["gate_ambiguous"]
    assert _codes(_spec(steps, [*base, ("g", "z"), ("g", "b", {"condition": "trudne"})])) == []
    assert _codes(
        _spec(
            steps,
            [*base, ("g", "z"), ("g", "b", {"condition": "x"}), ("a", "b", {"condition": "x"})],
        )
    ) == [
        "condition_source",
        "many_next",
    ]


def test_validation_step_needs_existing_pool():
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "c", "kind": "task", "pool": "nope"},
        {"id": "z", "kind": "end"},
    ]
    issues = validate(_spec(steps, [("a", "c"), ("c", "z")]))
    assert [(i.code, i.path) for i in issues] == [("processes.pool_missing", "steps.1.pool")]


def test_validation_agent_has_only_one_pool():
    steps = [{"id": "a", "kind": "task"}, {"id": "z", "kind": "end"}]
    pools = [{"id": "ag", "agent_id": "x"}, {"id": "ag2", "agent_id": "x"}]
    issues = validate(_spec(steps, [("a", "z")], pools=pools))
    assert [(i.code, i.path) for i in issues] == [
        ("processes.pool_agent_duplicate", "pools.1.agent_id")
    ]


def test_validation_trigger_event_and_legacy_schedule():
    ok = [{"id": "a", "kind": "task"}, {"id": "z", "kind": "end"}]
    base = _spec(ok, [("a", "z")])
    assert base.trigger.kind == "manual"

    def codes(**trigger: str) -> list[str]:
        return _codes(base.model_copy(update={"trigger": Trigger.model_validate(trigger)}))

    assert codes(kind="event") == ["trigger_event"]
    assert codes(kind="event", event="nowe zgłoszenie") == []
    # harmonogram to zwykłe zdarzenie: dawny start „Harmonogram” czyta się jako ręczny
    legacy = Trigger.model_validate(
        {"kind": "schedule", "schedule": "0 8 * * 1-5", "service_id": "s1", "params": {"a": 1}}
    )
    assert (legacy.kind, legacy.params) == ("manual", {})
    assert codes(kind="object") == ["trigger_object"]
    assert codes(kind="object", object_id="o1") == []


def test_migration_0012_moves_human_steps_into_task_options():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).parents[3] / "alembic" / "versions" / "0012_process_human_in_task.py"
    module_spec = importlib.util.spec_from_file_location("migration_0012", path)
    assert module_spec and module_spec.loader
    migration = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(migration)
    convert = migration.convert
    spec = {
        "name": "P",
        "pools": [
            {"id": "ag", "kind": "agent", "agent_id": "x"},
            {"id": "me", "kind": "human", "name": "Ja", "agent_id": None},
        ],
        "steps": [
            {"id": "q", "pool": "me", "kind": "question", "title": "Q", "instructions": "?"},
            {"id": "t", "pool": "ag", "kind": "task", "title": "T", "instructions": "x"},
            {"id": "ok", "pool": "me", "kind": "approval", "title": "OK", "max_rounds": 5},
            {"id": "z", "pool": "me", "kind": "end", "title": "K"},
        ],
        "edges": [
            {"id": "e1", "source": "q", "target": "t"},
            {"id": "e2", "source": "t", "target": "ok"},
            {"id": "e3", "source": "ok", "target": "z"},
            {"id": "e4", "source": "ok", "target": "t", "kind": "rework"},
        ],
        "start": "q",
    }
    assert convert(spec)
    migrated = ProcessSpec.model_validate(spec)
    assert [p.id for p in migrated.pools] == ["ag"]
    task = migrated.step("t")
    assert task and task.ask_human and task.approval and task.max_rounds == 5
    assert [(e.source, e.target, e.kind) for e in migrated.edges] == [("t", "z", "next")]
    assert migrated.start == "t" and migrated.step("z").pool == "ag"  # type: ignore[union-attr]
    assert validate(migrated) == []
    assert not convert(spec)  # druga migracja niczego nie zmienia


def test_wait_lives_in_system_pool_and_may_retry_an_earlier_step():
    pools = [{"id": "ag", "agent_id": "x"}, {"id": "system", "system": True}]
    steps = [
        {"id": "a", "kind": "task", "instructions": ""},  # zadanie bez focusu jest poprawne
        {"id": "w", "kind": "wait", "pool": "system", "wait_minutes": 15, "max_rounds": 2},
        {"id": "z", "kind": "end"},
    ]
    retry = [("a", "w"), ("w", "z"), ("w", "a", {"kind": "rework"})]
    assert _codes(_spec(steps, retry, pools=pools)) == []
    assert _codes(_spec(steps, retry[:2], pools=pools)) == []  # samo czekanie, potem dalej
    # oczekiwanie poza poolem systemowym i inny krok w poolu systemowym
    wrong = [{**steps[0], "pool": "system"}, {**steps[1], "pool": "ag"}, steps[2]]
    assert _codes(_spec(wrong, retry, pools=pools)) == ["system_pool", "system_pool"]


def test_system_pool_has_no_agent_and_error_path_needs_entry():
    import pytest
    from pydantic import ValidationError

    from modules.processes import Pool

    with pytest.raises(ValidationError):
        Pool.model_validate({"id": "s", "system": True, "agent_id": "x"})
    with pytest.raises(ValidationError):
        Pool.model_validate({"id": "a"})
    pools = [{"id": "ag", "agent_id": "x"}, {"id": "err", "agent_id": "y", "error": True}]
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "z", "kind": "end"},
        {"id": "fix", "kind": "task", "pool": "err"},
        {"id": "z2", "kind": "end", "pool": "err"},
    ]
    # kroki ścieżki błędu nie muszą być osiągalne ze startu
    assert _codes(_spec(steps, [("a", "z"), ("fix", "z2")], pools=pools)) == []
    # ścieżka błędu bez wejścia (pętla) — uwaga
    looped = [("a", "z"), ("fix", "z2"), ("z2", "fix")]
    assert "error_entry" in _codes(_spec(steps, looped, pools=pools))


def test_migration_0013_review_becomes_task_with_rejected_path():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).parents[3] / "alembic" / "versions" / "0013_process_review_is_task.py"
    module_spec = importlib.util.spec_from_file_location("migration_0013", path)
    assert module_spec and module_spec.loader
    migration = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(migration)
    spec = _three_agents("a", "b", "c")
    spec["steps"][2]["kind"] = "review"
    assert migration.convert(spec)
    migrated = ProcessSpec.model_validate(spec)
    assert migrated.step("review").kind == "task"  # type: ignore[union-attr]
    assert [e.kind for e in migrated.outgoing("review")] == ["next", "rework"]
    assert not migration.convert(spec)


def test_validation_error_edge():
    steps = [
        {"id": "a", "kind": "task"},
        {"id": "b", "kind": "task"},
        {"id": "z", "kind": "end"},
    ]
    base = [("a", "z"), ("b", "z")]
    # przewód „gdy błąd” z kroku do innego kroku jest poprawny i uosabia osiągalność celu
    assert _codes(_spec(steps, [*base, ("a", "b", {"kind": "error"})])) == []
    # najwyżej jeden z kroku; z końca nie ma
    assert "error_edge_duplicate" in _codes(
        _spec(steps, [*base, ("a", "b", {"kind": "error"}), ("a", "z", {"kind": "error"})])
    )
    assert "error_edge_from_end" in _codes(_spec(steps, [*base, ("z", "a", {"kind": "error"})]))


async def _published(client, container) -> tuple[str, list[str]]:
    ids = [await _agent(client, n) for n in ("Analityk", "Developer", "Recenzent")]
    created = (await client.post("/api/processes", json={"name": "Wytwarzanie"})).json()
    await client.put(f"/api/processes/{created['id']}", json=_three_agents(*ids))
    r = await client.post(f"/api/processes/{created['id']}/publish", json={})
    assert r.status_code == 200, r.text
    return created["id"], ids


async def test_publish_is_refused_when_process_is_not_ready(client):
    created = (await client.post("/api/processes", json={"name": "Pusty"})).json()
    r = await client.post(f"/api/processes/{created['id']}/publish", json={})
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "processes.not_ready"
    assert [i["code"] for i in r.json()["error"]["issues"]] == ["processes.empty"]


async def test_editing_draft_does_not_change_published_version_and_publish_makes_v2(client):
    pid, ids = await _published(client, None)
    draft = _three_agents(*ids) | {"description": "Zmieniony opis"}
    assert (await client.put(f"/api/processes/{pid}", json=draft)).status_code == 200
    detail = (await client.get(f"/api/processes/{pid}")).json()
    assert detail["has_unpublished_changes"] and detail["published_version"] == 1
    published = (await client.get(f"/api/processes/{pid}/versions/1")).json()
    assert published["spec"]["description"] == "Od wymagań do kodu"  # wersja 1 nietknięta

    # bez zmian względem publikacji nie ma czego publikować
    await client.post(f"/api/processes/{pid}/discard-draft")
    assert (await client.post(f"/api/processes/{pid}/publish", json={})).status_code == 409

    await client.put(f"/api/processes/{pid}", json=draft)
    r = await client.post(f"/api/processes/{pid}/publish", json={"note": "opis"})
    assert r.json()["published_version"] == 2


async def test_discard_draft_and_restore_copy_version_into_draft_without_publishing(client):
    pid, ids = await _published(client, None)
    await client.put(f"/api/processes/{pid}", json=_three_agents(*ids) | {"description": "v2"})
    await client.post(f"/api/processes/{pid}/publish", json={})
    await client.put(f"/api/processes/{pid}", json=_three_agents(*ids) | {"description": "szkic"})

    r = await client.post(f"/api/processes/{pid}/discard-draft")
    assert r.json()["spec"]["description"] == "v2" and not r.json()["has_unpublished_changes"]

    r = await client.post(f"/api/processes/{pid}/versions/1/restore")
    assert r.status_code == 200, r.text
    assert r.json()["spec"]["description"] == "Od wymagań do kodu"
    assert r.json()["published_version"] == 2 and r.json()["has_unpublished_changes"]
    assert (await client.post(f"/api/processes/{pid}/versions/9/restore")).status_code == 404


async def test_diff_lists_changed_steps_edges_and_fields_on_server(client):
    pid, ids = await _published(client, None)
    draft = _three_agents(*ids)
    draft["steps"][0]["title"] = "Analiza biznesowa"
    draft["description"] = "nowy"
    await client.put(f"/api/processes/{pid}", json=draft)
    out = (await client.get(f"/api/processes/{pid}/diff", params={"from": 1})).json()
    assert out["changed"] and out["fields"] == ["description"]
    assert [(s["id"], s["change"], s["fields"]) for s in out["steps"]] == [
        ("analyze", "changed", ["title"])
    ]
    same = (await client.get(f"/api/processes/{pid}/diff", params={"from": 1, "to": 1})).json()
    assert not same["changed"]


async def test_publish_needs_its_own_permission_and_is_audited(client, container):
    from sqlalchemy import select

    from modules.audit import AuditLog

    _pid, _ = await _published(client, container)
    async with container.db.sessionmaker() as s:
        actions = set(await s.scalars(select(AuditLog.action)))
    assert "process.publish" in actions
    assert identity_has_publish_for_process_author()


def identity_has_publish_for_process_author() -> bool:
    from modules.identity import ROLE_PERMISSIONS, Role

    return "process.publish" in ROLE_PERMISSIONS[Role.PROCESS_AUTHOR] and (
        "process.publish" not in ROLE_PERMISSIONS[Role.EXECUTOR]
    )


def test_record_match_old_process_loads_and_rules_are_validated():
    save = {"id": "z", "kind": "object_save", "object_id": "o1", "record_map": {"nip": "input:nip"}}
    old = _spec(
        [{"id": "a", "kind": "task"}, {**save, "record_mode": "upsert", "record_key": "nip"}],
        [("a", "z")],
    )
    assert old.steps[1].record_match == [] and old.steps[1].record_match_fallback == "create"
    rule = {
        "filters": {"op": "and", "items": [{"field": "nip", "op": "eq", "value": "data:po.nip"}]}
    }
    spec = _spec(
        [
            {"id": "a", "kind": "task"},
            {
                **save,
                "record_mode": "upsert",
                "record_match": [rule, {"filters": {"op": "and", "items": []}}],
            },
            {"id": "po", "kind": "task"},
        ],
        [("a", "z"), ("z", "po")],
    )
    found = [i for i in validate(spec) if i.code == "processes.object_match"]
    assert any("nie poprzedza" in i.message for i in found)
    assert any("Reguła 2" in i.message and "nie ma warunku" in i.message for i in found)
    # tryb zaawansowany nie wymaga pola klucza trybu prostego
    assert "object_key" not in _codes(spec)


async def test_record_match_field_must_exist_and_be_filterable(client):
    obj = {
        "name": "Klient reguł",
        "fields": [
            {"label": "NIP", "type": "text", "unique": True},
            {"label": "Opis", "type": "text"},
        ],
    }
    oid = (await client.post("/api/objects", json=obj)).json()["id"]
    await client.post(f"/api/objects/{oid}/publish", json={})
    agent = (await client.post("/api/agents", json={"name": "Ag", "role": "Ag"})).json()["id"]

    def cond(f):
        return {"filters": {"op": "and", "items": [{"field": f, "op": "eq", "value": "input:x"}]}}

    spec = {
        "name": "Reguły pól",
        "inputs": {"sections": [{"fields": [{"label": "X", "key": "x", "type": "text"}]}]},
        "pools": [{"id": "a", "agent_id": agent}, {"id": "system", "system": True}],
        "steps": [
            {"id": "t", "pool": "a", "kind": "task", "title": "T", "instructions": "x"},
            {
                "id": "z",
                "pool": "system",
                "kind": "object_save",
                "title": "Zapis",
                "object_id": oid,
                "record_mode": "upsert",
                "record_map": {"nip": "input:x"},
                "record_match": [cond("nip"), cond("opis"), cond("brak")],
            },
            {"id": "end", "pool": "a", "kind": "end", "title": "Koniec"},
        ],
        "edges": [
            {"id": "e1", "source": "t", "target": "z"},
            {"id": "e2", "source": "z", "target": "end"},
        ],
        "start": "t",
    }
    pid = (await client.post("/api/processes", json={"name": spec["name"]})).json()["id"]
    r = await client.put(f"/api/processes/{pid}", json=spec)
    assert r.status_code == 200, r.text
    bad = [i for i in r.json()["issues"] if i["code"] == "processes.object_match_field"]
    assert [i["path"] for i in bad] == ["steps.1.record_match.1", "steps.1.record_match.2"]


def test_source_from_step_after_or_on_other_branch_is_unreachable():
    """Źródło wartości tylko z kroku leżącego przed krokiem na drodze od startu (bramki, pętle, ścieżka błędu)."""
    from modules.processes.validation import reachable_before

    def review(step: str) -> dict:
        field = {"label": "X", "type": "text", "source": "step", "step": step}
        return {"read_only": True, "sections": [{"fields": [field]}]}

    steps = [
        {"id": "a", "kind": "task"},
        {"id": "g", "kind": "gate"},
        {"id": "b", "kind": "task"},
        {"id": "c", "kind": "task"},
        {"id": "r", "kind": "review", "form": review("c")},
        {"id": "z", "kind": "end"},
    ]
    edges = [
        ("a", "g"),
        ("g", "b", {"condition": "tak"}),
        ("g", "c"),
        ("b", "r"),
        ("r", "z"),
        ("c", "z"),
    ]
    spec = _spec(steps, edges)
    assert reachable_before(spec, "r") == {"a", "g", "b"}
    found = [i for i in validate(spec) if i.code == "processes.source_unreachable"]
    assert len(found) == 1 and "„C”" in found[0].message and found[0].params == {"step": "r"}
    # pętla: krok dalej w pętli jest też przed krokiem (droga wraca do niego)
    loop = _spec(
        [{**s, "form": review("r")} if s["id"] == "b" else s for s in steps],
        [*edges, ("r", "a", {"kind": "rework"})],
    )
    assert "r" in reachable_before(loop, "b")
    flagged = {i.params["step"] for i in validate(loop) if i.code == "processes.source_unreachable"}
    assert flagged == {"r"}  # tylko dawne odwołanie R do kroku C z innej gałęzi
    # ścieżka błędu widzi cały główny przebieg
    pools = [{"id": "ag", "agent_id": "x"}, {"id": "err", "error": True, "agent_id": "x"}]
    err = _spec(
        [
            {"id": "a", "kind": "task"},
            {"id": "z", "kind": "end"},
            {"id": "h", "kind": "review", "pool": "err", "form": review("a")},
            {"id": "hz", "kind": "end", "pool": "err"},
        ],
        [("a", "z"), ("h", "hz")],
        pools=pools,
    )
    assert reachable_before(err, "h") == {"a", "z"}
    assert "source_unreachable" not in _codes(err)


def test_gate_in_system_pool_decides_from_data_only():
    """Proces bez agentów: bramka w ścieżce systemowej działa na danych, bez agenta i bez tokenów."""
    pools = [{"id": "system", "system": True}]
    steps = [
        {"id": "a", "kind": "wait", "pool": "system", "wait_minutes": 1},
        {"id": "g", "kind": "gate", "pool": "system", "instructions": ""},
        {"id": "b", "kind": "wait", "pool": "system", "wait_minutes": 1},
        {"id": "z", "kind": "end", "pool": "system"},
    ]
    rule = {"when": {"source": "system:now", "op": "contains", "value": "2"}}
    ok = [("a", "g"), ("g", "b", rule), ("g", "z"), ("b", "z")]
    assert _codes(_spec(steps, ok, pools=pools)) == []
    verbal = [("a", "g"), ("g", "b", {"condition": "duża"}), ("g", "z"), ("b", "z")]
    assert "gate_system_data" in _codes(_spec(steps, verbal, pools=pools))
    # w torze agenta bramka słowna nadal jest poprawna
    in_agent = [{**s, "pool": "ag"} if s["id"] == "g" else s for s in steps]
    both = [{"id": "ag", "agent_id": "x"}, *pools]
    assert "gate_system_data" not in _codes(_spec(in_agent, verbal, pools=both))

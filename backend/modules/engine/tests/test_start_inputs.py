# SPDX-License-Identifier: LicenseRef-ABPM
"""Start procesu: stałe dane z bloczka startowego i parametry „Plik”."""

from modules.engine.tests.test_engine import _agent, _edge, _end, _process, _task
from modules.forms import Form, summarize, validate_values


def test_file_value_accepts_id_and_shows_name() -> None:
    form = Form.model_validate({"sections": [{"fields": [{"label": "Umowa", "type": "file"}]}]})
    values, issues = validate_values(form, {"umowa": "abc"})
    assert values == {"umowa": {"id": "abc"}} and not issues
    assert summarize(form, {"umowa": {"id": "abc", "name": "umowa.pdf"}}) == "- Umowa: umowa.pdf"
    assert validate_values(form, {})[1][0].code == "forms.required"


async def test_constants_and_files_reach_the_run(client, container, agent_reply) -> None:
    fake = agent_reply(lambda _: "ok")
    agent = await _agent(client, "Analityk")
    spec = {
        "name": "Z danymi",
        "pools": [{"id": "a", "agent_id": agent}],
        "steps": [_task("analiza"), _end()],
        "edges": [_edge(1, "analiza", "end")],
        "start": "analiza",
        "trigger": {"kind": "manual", "params": {"dzial": "Zakupy"}},
        "inputs": {
            "sections": [
                {
                    "fields": [
                        {"label": "Dział", "type": "text"},
                        {"label": "Umowa", "type": "file"},
                    ]
                }
            ]
        },
    }
    pid = await _process(client, spec)
    upload = await client.post("/api/files", files={"file": ("umowa.txt", b"tresc", "text/plain")})
    assert upload.status_code == 201, upload.text

    missing = await client.post(
        "/api/process-runs", json={"process_id": pid, "values": {"umowa": "brak"}}
    )
    assert missing.status_code == 422, missing.text

    body = {"process_id": pid, "values": {"umowa": upload.json()["id"]}}
    r = await client.post("/api/process-runs", json=body)
    assert r.status_code == 201, r.text
    await container.engine.wait(r.json()["id"])
    assert "Dział: Zakupy" in fake.prompts[0] and "Umowa: umowa.txt" in fake.prompts[0]
    assert "dołączyła pliki" in fake.prompts[0]

# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import csv
import io

from app.core.redaction import redact
from modules import audit
from modules.audit import ActorType


def test_redaction_masks_secret_keys_bearer_tokens_and_secret_records():
    data = {
        "password": "p",
        "api_key": "k",
        "nested": {"Authorization": "Bearer abcdefghijkl", "ok": 1},
        "headers": ["Basic dXNlcjpwYXNzd29yZA=="],
        "record": {"access": {"secret": True}, "body": {"value": "tajne"}, "title": "Klucz"},
        "flag_secret": False,
    }
    out = redact(data)
    assert out["password"] == out["api_key"] == "***"
    assert out["nested"] == {"Authorization": "***", "ok": 1}
    assert out["headers"] == ["Basic ***"]
    assert out["record"]["body"] == "***" and out["record"]["title"] == "Klucz"
    assert out["flag_secret"] is False


async def test_record_and_query_with_filters(db):
    async with db.sessionmaker() as s:
        audit.record(
            s, action="agent.create", actor_type=ActorType.USER, actor_id="u1", data={"token": "x"}
        )
        audit.record(
            s,
            action="agent.run",
            actor_type=ActorType.AGENT,
            actor_id="a1",
            run_id="r1",
            outcome="failure",
        )
        await s.commit()
        rows, total = await audit.query(s, audit.AuditQuery(outcome="failure"))
        assert total == 1 and rows[0].actor_id == "a1" and rows[0].run_id == "r1"
        rows, _ = await audit.query(s, audit.AuditQuery(action="agent.create"))
        assert rows[0].data == {"token": "***"}


async def test_large_data_is_truncated(db):
    async with db.sessionmaker() as s:
        entry = audit.record(s, action="x", actor_type="system", data={"text": "a" * 30_000})
        await s.commit()
    assert entry.data["truncated"] is True


async def test_csv_export_neutralizes_formula_injection(db):
    async with db.sessionmaker() as s:
        audit.record(s, action="x", actor_type="user", actor_id='=HYPERLINK("evil")')
        await s.commit()
        rows, _ = await audit.query(s, audit.AuditQuery())
    parsed = list(csv.DictReader(io.StringIO(audit.export_csv(rows))))
    assert parsed[0]["actor_id"].startswith("'=")


async def test_audit_api_lists_and_exports_and_audits_the_export(client, container):
    async with container.db.sessionmaker() as s:
        audit.record(s, action="agent.create", actor_type="user", actor_id="u1")
        await s.commit()
    r = await client.get("/api/audit?action=agent.create")
    assert r.status_code == 200 and r.json()["total"] == 1
    r = await client.get("/api/audit/export?format=csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["x-export-truncated"] == "0"
    r = await client.get("/api/audit?action=audit.export")
    item = r.json()["items"][0]
    assert r.json()["total"] == 1 and item["actor_type"] == "user" and item["actor_id"]

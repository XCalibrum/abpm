# SPDX-License-Identifier: LicenseRef-ABPM
"""Zmyślony sklep do testów: dane zdarzenia „nowe zamówienie” oraz usługa MOCK, skill i agent oceny kredytowej."""

from __future__ import annotations

import copy
from typing import Any

SERVICE_ID = "00000000-0000-4000-8000-00000000a001"
SKILL_ID = "00000000-0000-4000-8000-00000000b001"

ORDER: dict[str, Any] = {
    "customer": {
        "company": {"companyName": "Przykładowa Firma", "companyNumber": "00000001"},
        "orderCase": {
            "orderNumber": "ZAM-000001",
            "requestedLimit": 1000,
            "caseItem": [{"action": "Nowa karta", "type": "Zwykła", "express": True}],
        },
    }
}

CREDIT_RESPONSE: dict[str, Any] = {
    "requestStatus": "20",
    "requestNo": 12345,
    "header": [{"name": "Przykładowa Firma", "country": "PL"}],
    "detail": [{"limit": 100000}],
    "state": "SUCCESS",
}


def order() -> dict[str, Any]:
    return copy.deepcopy(ORDER)


def _operation(title: str, path: str, response: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": title,
        "method": "POST",
        "path": path,
        "body_schema": {"type": "object"},
        "response_example": response,
    }


BUNDLE: dict[str, Any] = {
    "format": "abpm.bundle/1",
    "services": [
        {
            "refs": [],
            "name": "Kredyty",
            "base_url": "https://credit.example.com/api",
            "source_format": "manual",
            "credential_id": None,
            "operations": {
                "identity_check": _operation(
                    "Weryfikacja firmy", "/identity", {"requestStatus": "20"}
                ),
                "credit_check": _operation("Ocena kredytowa", "/credit", CREDIT_RESPONSE),
            },
            "settings": {
                "active_environment": "test",
                "mock": True,
                "mock_active": {},
                "environments": {
                    "test": {"base_url": None, "credential_id": None},
                    "production": {"base_url": None, "credential_id": None},
                },
            },
        }
    ],
    "skills": [
        {
            "refs": [{"id": SERVICE_ID, "kind": "service", "name": "Kredyty"}],
            "name": "Kredyty",
            "instructions": "Sprawdzasz firmę i limit.",
            "tools": [
                {"service_id": SERVICE_ID, "operation": "identity_check"},
                {"service_id": SERVICE_ID, "operation": "credit_check"},
            ],
        }
    ],
    "agents": [
        {
            "refs": [{"id": SKILL_ID, "kind": "skill", "name": "Kredyty"}],
            "name": "Analityk",
            "role": "Ocena kredytowa",
            "skills": [SKILL_ID],
            "memory_mode": "forget",
        }
    ],
}


async def import_shop(client: Any) -> dict[str, dict[str, Any]]:
    r = await client.post("/api/transfer/bundle/import", json=copy.deepcopy(BUNDLE))
    assert r.status_code == 201, r.text
    return {
        "agents": {a["name"]: a for a in (await client.get("/api/agents")).json()["items"]},
        "services": {s["name"]: s for s in (await client.get("/api/services")).json()["items"]},
    }

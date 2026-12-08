# SPDX-License-Identifier: LicenseRef-ABPM
"""Osadzenia „Dane z ABPM” (D5): ``/embeddings`` serwera API zgodnego z OpenAI, model z Ustawień."""

from __future__ import annotations

import json

import httpx

from modules import settings


async def test_embed_without_model_returns_none(container):
    assert await container.runs.embed(["a"]) == (None, "")


async def test_embed_calls_openai_compatible_server_in_order(client, container, monkeypatch):
    for key, value in (
        (settings.OPENAI_BASE_URL, "http://llm.local/v1"),
        (settings.EMBEDDING_MODEL, "nomic-embed-text"),
    ):
        r = await client.put(f"/api/settings/{key}", json={"value": value})
        assert r.status_code == 200, r.text
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append({"url": str(request.url), **body})
        data = [
            {"index": i, "embedding": [float(i), 1.0]} for i in reversed(range(len(body["input"])))
        ]
        return httpx.Response(200, json={"data": data})

    real = httpx.AsyncClient

    def client(*args, **kwargs):
        return real(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    vectors, model = await container.runs.embed(["pierwszy", "drugi"])
    assert model == "nomic-embed-text"
    assert vectors == [[0.0, 1.0], [1.0, 1.0]]  # kolejność wg index, nie wg odpowiedzi
    assert seen[0]["url"] == "http://llm.local/v1/embeddings" and seen[0]["input"] == [
        "pierwszy",
        "drugi",
    ]

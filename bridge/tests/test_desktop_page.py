# SPDX-License-Identifier: LicenseRef-ABPM
"""XBPM Desktop (PWA) pod adresem mostu: tylko gdy XBPM na to pozwala, a jego strumienie idą na bieżąco."""

import httpx

from abpm_bridge import Config, create_app


class Xbpm:
    def __init__(self, allowed: bool) -> None:
        self.allowed = allowed
        self.seen: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        if request.url.path == "/api/bridge/ext/desktop-web":
            return httpx.Response(204 if self.allowed else 404)
        if request.url.path.endswith("/events"):
            return httpx.Response(
                200,
                stream=httpx.ByteStream(b"data: 1\n\ndata: 2\n\n"),
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(200, json={"items": []})


class Transport(httpx.AsyncBaseTransport):
    """Jak prawdziwe połączenie: treść odpowiedzi nie jest wczytana z góry, więc można ją przekazywać strumieniem."""

    def __init__(self, xbpm: Xbpm) -> None:
        self.xbpm = xbpm

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return self.xbpm(request)


async def _get(xbpm: Xbpm, url: str, method: str = "GET"):
    app = create_app(Config(target="http://xbpm:8000"), Transport(xbpm))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("203.0.113.7", 1)),
            base_url="https://most.firma.pl",
        ) as client:
            return await client.request(method, url)


async def test_desktop_page_is_served_when_xbpm_allows():
    xbpm = Xbpm(True)
    r = await _get(xbpm, "/desktop/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "XBPM" in r.text
    # adres bez pliku (np. wejście z aplikacji) też daje stronę, plik z kropką, którego nie ma, nie
    assert (await _get(xbpm, "/desktop/cokolwiek")).status_code == 200
    assert (await _get(xbpm, "/desktop/brak.js")).status_code == 404
    sw = await _get(xbpm, "/desktop/sw.js")
    assert sw.status_code == 200 and sw.headers["service-worker-allowed"] == "/desktop/"
    assert (await _get(xbpm, "/desktop")).status_code == 308


async def test_desktop_page_is_served_right_after_the_machine_starts(monkeypatch):
    # time.monotonic liczy od startu maszyny: tuż po nim pierwsze pytanie też musi trafić do XBPM
    monkeypatch.setattr("abpm_bridge.app.time.monotonic", lambda: 5.0)
    assert (await _get(Xbpm(True), "/desktop/")).status_code == 200


async def test_desktop_page_is_hidden_when_xbpm_refuses():
    r = await _get(Xbpm(False), "/desktop/")
    assert r.status_code == 404 and r.json()["error"]["code"] == "bridge.not_found"


async def test_desktop_page_cannot_leave_its_directory():
    for path in ("/desktop/../app.py", "/desktop/%2e%2e/app.py", "/desktop/..%2fapp.py"):
        r = await _get(Xbpm(True), path)
        assert r.status_code in (200, 404)
        assert "create_app" not in r.text


async def test_event_streams_and_conversation_routes_pass():
    xbpm = Xbpm(True)
    r = await _get(xbpm, "/api/ext/v1/conversations/c1/messages/r1/events")
    assert r.status_code == 200 and r.text == "data: 1\n\ndata: 2\n\n"
    assert r.headers["x-accel-buffering"] == "no"
    assert xbpm.seen[-1].url.path == "/api/bridge/ext/v1/conversations/c1/messages/r1/events"
    r = await _get(xbpm, "/api/ext/v1/agents")
    assert r.status_code == 200
    r = await _get(xbpm, "/api/ext/v1/tasks/events")
    assert xbpm.seen[-1].url.path == "/api/bridge/ext/v1/tasks/events"
    assert (await _get(xbpm, "/api/ext/v1/conversations/c1", "PUT")).status_code == 405

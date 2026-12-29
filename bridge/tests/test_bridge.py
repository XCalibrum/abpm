# SPDX-License-Identifier: LicenseRef-ABPM
import httpx
import pytest

from abpm_bridge import Config, create_app


class Upstream:
    """Atrapa XBPM: zapamiętuje, co do niej doszło."""

    def __init__(self) -> None:
        self.seen: list[httpx.Request] = []
        self.reply = httpx.Response(202, json={"event_id": "e1"})
        self.error: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        if self.error:
            raise self.error
        return self.reply


async def _call(upstream: Upstream, method: str, url: str, config: Config | None = None, **kw):
    app = create_app(config or Config(target="http://xbpm:8000"), httpx.MockTransport(upstream))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("203.0.113.7", 1234)),
            base_url="http://hooks.firma.pl",
        ) as client:
            return await client.request(method, url, **kw)


async def test_webhook_goes_to_bridge_path_with_credentials_untouched():
    up = Upstream()
    body = b'{"a":  1}'  # podpis HMAC liczy się z surowych bajtów
    r = await _call(
        up,
        "POST",
        "/api/hooks/tok_EN-1?x=1&y=%20a",
        content=body,
        headers={
            "Authorization": "Bearer abc",
            "X-Hub-Signature-256": "sha256=ff",
            "Idempotency-Key": "k1",
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 202 and r.json() == {"event_id": "e1"}
    sent = up.seen[0]
    assert str(sent.url) == "http://xbpm:8000/api/bridge/hooks/tok_EN-1?x=1&y=%20a"
    assert sent.content == body
    assert sent.headers["authorization"] == "Bearer abc"
    assert sent.headers["x-hub-signature-256"] == "sha256=ff"
    assert sent.headers["idempotency-key"] == "k1"
    assert sent.headers["content-type"] == "application/json"


async def test_sender_cannot_pass_cookies_or_spoof_address():
    up = Upstream()
    up.reply = httpx.Response(200, text="ok", headers={"Set-Cookie": "s=1", "Server": "xbpm"})
    r = await _call(
        up,
        "GET",
        "/api/hooks/abc",
        headers={
            "Cookie": "abpm_session=ukradziona",
            "X-Forwarded-For": "127.0.0.1",
            "X-Real-IP": "127.0.0.1",
            "Connection": "x-secret",
            "X-Secret": "1",
        },
    )
    sent = up.seen[0]
    assert "cookie" not in sent.headers and "x-real-ip" not in sent.headers
    assert "x-secret" not in sent.headers
    assert sent.headers["x-forwarded-for"] == "203.0.113.7"
    assert "set-cookie" not in r.headers and "server" not in r.headers
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "/api/trigger-services",
        "/api/login",
        "/api/health",
        "/api/internal/promote",
        "/api/bridge/hooks/abc",
        "/api/hooks/abc/def",
        "/api/hooks/..%2F..%2Fusers",
        "/api/hooks/%2e%2e",
        "/",
    ],
)
async def test_nothing_else_is_reachable(path):
    up = Upstream()
    r = await _call(up, "GET", path)
    assert r.status_code == 404 and not up.seen


async def test_soap_oauth_and_jwks_are_forwarded():
    up = Upstream()
    for method, path in (
        ("POST", "/api/soap/abc"),
        ("POST", "/api/oauth/token"),
        ("GET", "/api/oauth/jwks"),
    ):
        await _call(up, method, path)
    assert [r.url.path for r in up.seen] == [
        "/api/bridge/soap/abc",
        "/api/bridge/oauth/token",
        "/api/bridge/oauth/jwks",
    ]
    r = await _call(up, "DELETE", "/api/hooks/abc")
    assert r.status_code == 405 and len(up.seen) == 3


async def test_app_api_routes_are_forwarded_but_not_consent():
    up = Upstream()
    for method, path in (
        ("POST", "/api/ext/oauth/token"),
        ("POST", "/api/ext/oauth/revoke"),
        ("GET", "/api/ext/v1/processes"),
        ("POST", "/api/ext/v1/runs"),
        ("GET", "/api/ext/v1/runs/0f6c-run_1"),
        ("GET", "/api/ext/v1/tasks"),
        ("GET", "/api/ext/v1/objects/o1/records/r1"),
        ("GET", "/.well-known/oauth-authorization-server"),
    ):
        await _call(up, method, path)
    assert [r.url.path for r in up.seen] == [
        "/api/bridge/ext/oauth/token",
        "/api/bridge/ext/oauth/revoke",
        "/api/bridge/ext/v1/processes",
        "/api/bridge/ext/v1/runs",
        "/api/bridge/ext/v1/runs/0f6c-run_1",
        "/api/bridge/ext/v1/tasks",
        "/api/bridge/ext/v1/objects/o1/records/r1",
        "/api/bridge/.well-known/oauth-authorization-server",
    ]
    for method, path in (
        ("POST", "/api/ext/oauth/authorize"),
        ("POST", "/api/ext/oauth/request"),
        ("GET", "/api/ext/grants"),
        ("GET", "/api/ext/v1/objects/o%201/records/r1"),
    ):
        r = await _call(up, method, path)
        assert r.status_code == 404, path
    assert len(up.seen) == 8


async def test_target_with_path_prefix():
    up = Upstream()
    await _call(up, "POST", "/api/hooks/abc", Config(target="https://firma.lan/xbpm"))
    assert str(up.seen[0].url) == "https://firma.lan/xbpm/api/bridge/hooks/abc"


async def test_limits():
    up = Upstream()
    small = Config(target="http://xbpm", max_body=8)
    r = await _call(up, "POST", "/api/hooks/abc", small, content=b"123456789")
    assert r.status_code == 413 and not up.seen

    app = create_app(Config(target="http://xbpm", rate_limit=2), httpx.MockTransport(up))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://b"
        ) as client:
            codes = [(await client.post("/api/hooks/abc")).status_code for _ in range(3)]
    assert codes == [202, 202, 429]


@pytest.mark.parametrize(
    "error, status",
    [(httpx.ConnectError("secret-host"), 502), (httpx.ReadTimeout("secret-host"), 504)],
)
async def test_unreachable_xbpm_gives_no_details(error, status):
    up = Upstream()
    up.error = error
    r = await _call(up, "POST", "/api/hooks/abc")
    assert r.status_code == status and "secret-host" not in r.text


def test_config_from_env():
    cfg = Config.from_env(
        {"ABPM_BRIDGE_TARGET": "http://api:8000/", "ABPM_BRIDGE_PORT": "9000", "OTHER": "x"}
    )
    assert cfg.target == "http://api:8000" and cfg.port == 9000
    for bad in ("", "api:8000", "file:///etc/passwd", "http://api?x=1"):
        with pytest.raises(ValueError):
            Config.from_env({"ABPM_BRIDGE_TARGET": bad})


async def test_public_page_calls_go_to_bridge_paths_and_owner_paths_do_not():
    up = Upstream()
    up.reply = httpx.Response(206, content=b"abc", headers={"Content-Range": "bytes 0-2/9"})
    base = "/api/public-pages/tok/pages/p1/components/c1"
    r = await _call(up, "GET", f"{base}/media/r1", headers={"Range": "bytes=0-2"})
    assert r.status_code == 206 and r.headers["content-range"] == "bytes 0-2/9"
    assert str(up.seen[0].url) == f"http://xbpm:8000/api/bridge{base[4:]}/media/r1"
    assert (await _call(up, "DELETE", f"{base}/form/r1")).status_code in (404, 405)
    assert (await _call(up, "PUT", "/api/pages/p1/public")).status_code == 404
    assert len(up.seen) == 1


async def test_public_page_preflight_and_cors_pass_through():
    up = Upstream()
    up.reply = httpx.Response(204, headers={"Access-Control-Allow-Origin": "https://firma.pl"})
    path = "/api/public-pages/tok/pages/p1/components/c1/form"
    headers = {"Origin": "https://firma.pl", "Access-Control-Request-Method": "POST"}
    r = await _call(up, "OPTIONS", path, headers=headers)
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == "https://firma.pl"
    assert up.seen[0].headers["origin"] == "https://firma.pl"
    assert str(up.seen[0].url) == f"http://xbpm:8000/api/bridge{path[4:]}"


async def test_addon_public_page_and_api():
    up = Upstream()
    token = "t" * 24
    page = await _call(up, "GET", f"/public/x/demo/{token}")
    assert page.status_code == 200 and "x.js" in page.text and not up.seen
    assert "style-src 'self' 'unsafe-inline'" in page.headers["content-security-policy"]
    loader = await _call(up, "GET", "/public/assets/x.js")
    assert loader.status_code == 200 and "mount" in loader.text
    for path in ("public.js", token, f"{token}/say", f"{token}/a/b/c"):
        method = "POST" if path.endswith("say") else "GET"
        await _call(up, method, f"/api/public-x/demo/{path}")
        assert str(up.seen[-1].url) == f"http://xbpm:8000/api/bridge/public-x/demo/{path}"
    count = len(up.seen)
    assert (await _call(up, "GET", f"/api/public-x/demo/{token}/a.b")).status_code == 404
    assert (await _call(up, "DELETE", f"/api/public-x/demo/{token}")).status_code == 405
    assert len(up.seen) == count

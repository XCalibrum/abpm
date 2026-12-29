# SPDX-License-Identifier: LicenseRef-ABPM
import httpx

from tests.test_bridge import Upstream, _call


async def test_form_page_is_served_by_the_bridge_itself():
    up = Upstream()
    page = await _call(up, "GET", "/public/form/tok_1")
    assert page.status_code == 200 and "/public/assets/form.js" in page.text
    assert page.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    script = await _call(up, "GET", "/public/assets/form.js")
    assert script.status_code == 200 and "/api/public-forms/" in script.text
    # motyw „Morze” nie potrzebuje dodatkowych plików: Worker przepuszcza tylko html, js i css
    style = await _call(up, "GET", "/public/assets/form.css")
    assert "body.ocean" in style.text and "/public/assets/" not in style.text
    assert "img-src 'self' data:" in page.headers["content-security-policy"]
    assert (await _call(up, "GET", "/public/assets/brak.js")).status_code == 404
    assert not up.seen


async def test_form_calls_go_to_bridge_paths():
    up = Upstream()
    for method, path in (
        ("GET", "/api/public-forms/abc"),
        ("POST", "/api/public-forms/abc"),
        ("POST", "/api/form-api/abc"),
        ("GET", "/api/form-api/abc/openapi.json"),
        ("GET", "/api/public-forms/abc/answers/e1"),
        ("GET", "/api/public-forms/abc/answers/e1/files/f1"),
    ):
        assert (await _call(up, method, path)).status_code == 202
        assert up.seen[-1].url.path == path.replace("/api/", "/api/bridge/", 1)


async def test_cors_of_form_api_comes_from_xbpm():
    up = Upstream()
    up.reply = httpx.Response(
        204,
        headers={
            "Access-Control-Allow-Origin": "https://portal.przyklad.pl",
            "Access-Control-Allow-Headers": "Content-Type, Idempotency-Key, Authorization",
            "Vary": "Origin",
        },
    )
    head = {"Origin": "https://portal.przyklad.pl", "Access-Control-Request-Method": "POST"}
    r = await _call(up, "OPTIONS", "/api/form-api/abc", headers=head)
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == "https://portal.przyklad.pl"
    assert r.headers["vary"] == "Origin"
    sent = up.seen[-1]
    assert sent.method == "OPTIONS" and sent.headers["origin"] == "https://portal.przyklad.pl"
    assert (await _call(up, "OPTIONS", "/api/hooks/abc")).status_code == 405


async def test_answer_file_keeps_its_download_name():
    up = Upstream()
    up.reply = httpx.Response(
        200,
        content=b"dane",
        headers={
            "Content-Type": "text/csv",
            "Content-Disposition": 'attachment; filename="raport.csv"',
        },
    )
    r = await _call(up, "GET", "/api/public-forms/abc/answers/e1/files/f1")
    assert r.headers["content-disposition"] == 'attachment; filename="raport.csv"'
    assert (await _call(up, "POST", "/api/public-forms/abc/answers/e1")).status_code == 405
    assert up.seen[-1].url.path == "/api/bridge/public-forms/abc/answers/e1/files/f1"


def test_form_script_has_the_conversation_view():
    from pathlib import Path

    script = (Path(__file__).parents[1] / "abpm_bridge" / "static" / "form.js").read_text(
        encoding="utf-8"
    )
    assert "/answers/" in script and "continue_from" in script and "def.conversation" in script


async def test_guest_sign_in_goes_through_with_its_header():
    up = Upstream()
    for path in ("code", "login", "logout"):
        url = f"/api/public-forms/abc/guest/{path}"
        r = await _call(up, "POST", url, headers={"X-XBPM-Guest": "sesja"})
        assert r.status_code == 202
        assert up.seen[-1].url.path == f"/api/bridge/public-forms/abc/guest/{path}"
        assert up.seen[-1].headers["x-xbpm-guest"] == "sesja"


async def test_page_guest_sign_in_goes_through():
    up = Upstream()
    for path in ("code", "login", "logout"):
        url = f"/api/public-pages/tok/guest/{path}"
        r = await _call(up, "POST", url, headers={"X-XBPM-Guest": "sesja"})
        assert r.status_code == 202
        assert up.seen[-1].url.path == f"/api/bridge/public-pages/tok/guest/{path}"

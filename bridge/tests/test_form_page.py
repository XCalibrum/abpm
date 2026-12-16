# SPDX-License-Identifier: LicenseRef-ABPM
from tests.test_bridge import Upstream, _call


async def test_form_page_is_served_by_the_bridge_itself():
    up = Upstream()
    page = await _call(up, "GET", "/public/form/tok_1")
    assert page.status_code == 200 and "/public/assets/form.js" in page.text
    assert page.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in page.headers["content-security-policy"]
    script = await _call(up, "GET", "/public/assets/form.js")
    assert script.status_code == 200 and "/api/public-forms/" in script.text
    assert (await _call(up, "GET", "/public/assets/brak.js")).status_code == 404
    assert not up.seen


async def test_form_calls_go_to_bridge_paths():
    up = Upstream()
    for method, path in (
        ("GET", "/api/public-forms/abc"),
        ("POST", "/api/public-forms/abc"),
        ("POST", "/api/form-api/abc"),
        ("GET", "/api/form-api/abc/openapi.json"),
    ):
        assert (await _call(up, method, path)).status_code == 202
        assert up.seen[-1].url.path == path.replace("/api/", "/api/bridge/", 1)

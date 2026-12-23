# SPDX-License-Identifier: LicenseRef-ABPM
"""Podpis SigV4: oficjalne wektory testowe (aws-sig-v4-test-suite i przykład IAM), stały zegar."""

from datetime import UTC, datetime

import httpx
import pytest

from modules.services.sigv4 import SigV4Auth, sign

NOW = datetime(2015, 8, 30, 12, 36, 0, tzinfo=UTC)
ACCESS, SECRET = "AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"


def _sign(method, url, *, service="service", headers=None, **kw):
    url = httpx.URL(url)
    return sign(
        method=method,
        url=url,
        headers={"Host": url.netloc.decode(), **(headers or {})},
        body=kw.pop("body", b""),
        access_key_id=ACCESS,
        secret_access_key=SECRET,
        region="us-east-1",
        service=service,
        now=NOW,
        content_hash_header=False,
        **kw,
    )


@pytest.mark.parametrize(
    ("method", "url", "signature"),
    [
        (
            "GET",
            "https://example.amazonaws.com/",
            "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31",
        ),
        (
            "POST",
            "https://example.amazonaws.com/",
            "5da7c1a2acd57cee7505fc6676e4e544621c30862966e37dddb68e92efbe5d6b",
        ),
        (
            "GET",
            "https://example.amazonaws.com/?Param2=value2&Param1=value1",
            "b97d918cfa904a5beff61c982a1b6f458b799221646efd99d3219ec94cdf2500",
        ),
    ],
)
def test_official_vectors(method, url, signature):
    auth = _sign(method, url)["Authorization"]
    assert auth == (
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
        f"SignedHeaders=host;x-amz-date, Signature={signature}"
    )


def test_iam_example_signs_content_type():
    headers = _sign(
        "GET",
        "https://iam.amazonaws.com/?Action=ListUsers&Version=2010-05-08",
        service="iam",
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "Accept": "application/json",  # niepodpisywany
        },
    )
    assert headers["Authorization"].endswith(
        "SignedHeaders=content-type;host;x-amz-date, "
        "Signature=5d672d79c15b13162d9279b0855cfba6789a8edb4c82c400e06b5924a6f2b5d7"
    )


def test_session_token_and_body_hash_are_signed():
    url = httpx.URL("https://api.example.com/x")
    headers = sign(
        method="POST",
        url=url,
        headers={"Host": "api.example.com"},
        body=b"{}",
        access_key_id=ACCESS,
        secret_access_key=SECRET,
        session_token="tok",
        region="eu-test-1",
        service="svc",
        now=NOW,
    )
    assert headers["X-Amz-Security-Token"] == "tok"
    assert "host;x-amz-content-sha256;x-amz-date;x-amz-security-token" in headers["Authorization"]


def test_path_encoding_is_taken_from_the_credential():
    url = "https://store.example.com/bucket/a%20b//c"
    double = _sign("GET", url)["Authorization"]
    single = _sign("GET", url, path_encoding="single")["Authorization"]
    assert double != single
    # tryb double normalizuje podwójny ukośnik, single traktuje ścieżkę jako nazwę obiektu
    assert double == _sign("GET", "https://store.example.com/bucket/a%20b/c")["Authorization"]
    assert single != _sign("GET", url.replace("//c", "/c"), path_encoding="single")["Authorization"]


async def test_auth_signs_the_request_httpx_sends():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    auth = SigV4Auth(
        {"access_key_id": " AK ", "secret_access_key": "SK\n"}, {"region": "r1", "service": "s1"}
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler), auth=auth) as client:
        await client.post("https://api.example.com/mcp", json={"a": 1}, headers={"X-Own": "1"})
    sent = seen[0].headers
    assert sent["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AK/")
    assert "/r1/s1/aws4_request" in sent["authorization"]
    assert "content-type;host;x-amz-content-sha256;x-amz-date," in sent["authorization"]
    assert "x-amz-security-token" not in sent and "SK" not in repr(auth)

# SPDX-License-Identifier: LicenseRef-ABPM
"""Podpis żądań HTTP w standardzie SigV4 (``AWS4-HMAC-SHA256``), bez zależności od SDK dostawcy.

Podpis powstaje dla każdego żądania osobno (metoda, adres, nagłówki, skrót treści, czas), dlatego zamiast stałych
nagłówków jest ``httpx.Auth``: httpx wywołuje go tuż przed wysłaniem, na dokładnie tych bajtach, które pójdą.
Wszystko, co zależy od usługi (region, nazwa usługi, kodowanie ścieżki), pochodzi z poświadczenia.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Generator, Mapping
from datetime import UTC, datetime
from urllib.parse import quote, unquote, unquote_plus

import httpx

KIND = "sigv4"
ALGORITHM = "AWS4-HMAC-SHA256"
#: ``double`` (domyślnie): ścieżka normalizowana i kodowana ponownie. ``single``: magazyny obiektów zgodne
#: z S3, gdzie ścieżka to nazwa obiektu i wolno jej użyć tylko raz zakodowanej, bez normalizacji
PATH_ENCODINGS = ("double", "single")
_UNRESERVED = "-_.~"
_OWN_HEADERS = ("authorization", "x-amz-date", "x-amz-security-token", "x-amz-content-sha256")


def _normalize(path: str) -> str:
    out: list[str] = []
    for part in path.split("/"):
        if part == "..":
            if out:
                out.pop()
        elif part not in ("", "."):
            out.append(part)
    tail = "/" if out and path.endswith(("/", "/.", "/..")) else ""
    return "/" + "/".join(out) + tail


def _canonical_path(path: str, encoding: str) -> str:
    if encoding == "single":
        return quote(unquote(path or "/"), safe=_UNRESERVED + "/")
    return quote(_normalize(path or "/"), safe=_UNRESERVED + "/")


def _canonical_query(query: str) -> str:
    pairs = []
    for part in query.split("&"):
        if not part:
            continue
        key, _, value = part.partition("=")
        pairs.append(
            (
                quote(unquote_plus(key), safe=_UNRESERVED),
                quote(unquote_plus(value), safe=_UNRESERVED),
            )
        )
    return "&".join(f"{k}={v}" for k, v in sorted(pairs))


def _hmac(key: bytes, message: str) -> bytes:
    return hmac.new(key, message.encode(), hashlib.sha256).digest()


def sign(
    *,
    method: str,
    url: httpx.URL,
    headers: Mapping[str, str],
    body: bytes,
    access_key_id: str,
    secret_access_key: str,
    region: str,
    service: str,
    session_token: str = "",
    path_encoding: str = "double",
    now: datetime | None = None,
    content_hash_header: bool = True,
) -> dict[str, str]:
    """Nagłówki do dodania do żądania. ``headers`` muszą zawierać ``Host``; podpisywane są ``host``,
    ``content-type`` i ``x-amz-*`` (reszta może się jeszcze zmienić po drodze, np. ``Accept-Encoding``)."""
    stamp = (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    scope = f"{stamp[:8]}/{region}/{service}/aws4_request"
    payload_hash = hashlib.sha256(body).hexdigest()
    added = {"X-Amz-Date": stamp}
    if session_token:
        added["X-Amz-Security-Token"] = session_token
    if content_hash_header:
        added["X-Amz-Content-Sha256"] = payload_hash

    signed: dict[str, str] = {}
    for name, value in (*headers.items(), *added.items()):
        low = name.lower()
        if low in ("host", "content-type") or low.startswith("x-amz-"):
            signed[low] = " ".join(value.split())
    names = ";".join(sorted(signed))
    raw_path = url.raw_path.decode("ascii").partition("?")[0]
    canonical = "\n".join(
        [
            method.upper(),
            _canonical_path(raw_path, path_encoding),
            _canonical_query(url.query.decode("ascii")),
            "".join(f"{n}:{signed[n]}\n" for n in sorted(signed)),
            names,
            payload_hash,
        ]
    )
    to_sign = "\n".join([ALGORITHM, stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = f"AWS4{secret_access_key}".encode()
    for part in (stamp[:8], region, service, "aws4_request"):
        key = _hmac(key, part)
    signature = _hmac(key, to_sign).hex()
    added["Authorization"] = (
        f"{ALGORITHM} Credential={access_key_id}/{scope}, SignedHeaders={names}, "
        f"Signature={signature}"
    )
    return added


class SigV4Auth(httpx.Auth):
    """Podpisuje każde żądanie klienta httpx kluczami z poświadczenia."""

    requires_request_body = True

    def __init__(self, secret: Mapping[str, str], meta: Mapping[str, str]) -> None:
        self._access = secret["access_key_id"].strip()
        self._secret = secret["secret_access_key"].strip()
        self._token = secret.get("session_token", "").strip()
        self.region = meta["region"].strip()
        self.service = meta["service"].strip()
        self.path_encoding = meta.get("path_encoding") or PATH_ENCODINGS[0]

    def __repr__(self) -> str:  # nigdy nie wypisuj kluczy
        return f"SigV4Auth(region={self.region!r}, service={self.service!r})"

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        for name in _OWN_HEADERS:
            request.headers.pop(name, None)
        request.headers.update(
            sign(
                method=request.method,
                url=request.url,
                headers=request.headers,
                body=request.content,
                access_key_id=self._access,
                secret_access_key=self._secret,
                session_token=self._token,
                region=self.region,
                service=self.service,
                path_encoding=self.path_encoding,
            )
        )
        yield request

# SPDX-License-Identifier: LicenseRef-ABPM
"""Połączenia wychodzące: ochrona przed SSRF i fabryka klientów HTTP.

Instalacje on-premise łączą się z systemami w sieci firmowej, więc adresy prywatne
(RFC 1918) są domyślnie dozwolone. Zawsze blokowane: loopback, link-local (w tym
metadane chmury 169.254.169.254), multicast, adresy nieokreślone — także w postaci
IPv4-mapped (``::ffff:127.0.0.1``), 6to4 i NAT64. Lista dodatkowych zakazanych sieci
i lista dozwolonych hostów są konfigurowalne.

Ochrona przed DNS rebinding: adres jest rozwiązywany i sprawdzany RAZ, a połączenie idzie
dokładnie pod sprawdzony adres IP (nagłówek ``Host`` i SNI zostają z nazwy hosta, więc TLS
nadal weryfikuje certyfikat nazwy). Przekierowania nie są śledzone (``follow_redirects=False``);
gdyby klient je włączył, każdy kolejny adres przechodzi tę samą kontrolę. Odpowiedź ma twardy
limit rozmiaru i całkowitego czasu pobierania.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import socket
import ssl
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core import world

MAX_RESPONSE_BYTES = 5 * 1024 * 1024
CLOSED_IN_WORLD = "Bliźniak nie łączy się z siecią."
MAX_PINNED_ADDRESSES = 4  # tyle sprawdzonych adresów próbujemy po kolei przy błędzie połączenia
# metadane chmur poza 169.254.0.0/16 (które i tak jest blokowane jako link-local)
METADATA_CIDRS = (
    "100.100.100.200/32",  # Alibaba Cloud
    "168.63.129.16/32",  # Azure wireserver
    "192.0.0.192/32",  # Oracle Cloud
    "fd00:ec2::/32",  # AWS IMDS (IPv6)
)
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
#: przestrzeń współdzielona operatorów (CGNAT, też Tailscale): ``is_private`` jej nie obejmuje, a to sieć wewnętrzna
_SHARED = ipaddress.ip_network("100.64.0.0/10")


def quiet_http_logs() -> None:
    """httpx na poziomie INFO loguje pełny adres żądania (z kluczem API w query) — wyciszamy."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


class OutboundDenied(Exception):
    def __init__(self, message: str, technical: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.technical = technical


def _embedded_addresses(
    ip: ipaddress.IPv4Address | ipaddress.IPv6Address,
) -> list[ipaddress.IPv4Address]:
    """Adresy IPv4 ukryte w IPv6 (mapped ``::ffff:a.b.c.d``, 6to4 ``2002::/16``, NAT64, Teredo)."""
    if not isinstance(ip, ipaddress.IPv6Address):
        return []
    out = [a for a in (ip.ipv4_mapped, ip.sixtofour) if a is not None]
    if ip in _NAT64:
        out.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    if ip.teredo is not None:  # 2001:0::/32 (RFC 4380): serwer i klient (ten w postaci zanegowanej)
        out.extend(ip.teredo)
    return out


@dataclass(frozen=True)
class OutboundPolicy:
    allow_private: bool = True
    deny_cidrs: tuple[str, ...] = ()
    allow_hosts: tuple[str, ...] = ()  # hosty zawsze dozwolone (np. lokalny model AI)
    allow_loopback: bool = False
    _deny: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...] = field(
        init=False, repr=False, default=()
    )

    def __post_init__(self) -> None:
        nets = (ipaddress.ip_network(c) for c in (*METADATA_CIDRS, *self.deny_cidrs))
        object.__setattr__(self, "_deny", tuple(nets))

    def _check_ip(self, ip: ipaddress.IPv4Address | ipaddress.IPv6Address, host: str) -> None:
        for inner in _embedded_addresses(ip):  # ::ffff:127.0.0.1, 6to4, NAT64 → adres IPv4
            self._check_ip(inner, host)
        if ip.is_loopback:
            if not self.allow_loopback:
                raise OutboundDenied("Adres lokalny serwera jest zablokowany.", f"{host}→{ip}")
            return  # ::1 ma też flagę is_reserved, a dozwolony loopback ma działać i po IPv6

        if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise OutboundDenied("Ten adres sieciowy jest zablokowany.", f"{host}→{ip}")
        if (ip.is_private or ip in _SHARED) and not ip.is_loopback and not self.allow_private:
            raise OutboundDenied("Adresy sieci prywatnej są zablokowane.", f"{host}→{ip}")
        if any(ip in net for net in self._deny):
            raise OutboundDenied("Ten adres sieciowy jest zablokowany.", f"{host}→{ip}")

    def _target(self, url: str) -> tuple[str, int] | None:
        """Sprawdza adres bez DNS; zwraca (host, port) do rozwiązania albo ``None``, gdy gotowe."""
        world.forbid("http", CLOSED_IN_WORLD)
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise OutboundDenied("Dozwolone są tylko adresy http i https.", url[:200])
        if parts.username or parts.password:
            raise OutboundDenied("Adres nie może zawierać loginu ani hasła.", parts.hostname)
        host = parts.hostname.lower()
        if host in {h.lower() for h in self.allow_hosts}:
            return None
        try:
            self._check_ip(ipaddress.ip_address(host), host)
            return None
        except ValueError:
            pass
        return host, parts.port or 443

    def _check_infos(self, host: str, infos: Sequence[tuple[Any, ...]]) -> list[str]:
        """Sprawdza wszystkie rozwiązane adresy; zwraca je bez powtórzeń (kolejność DNS).

        Nazwa komputera w sieci (Windows) rozwiązuje się także na IPv6 link-local ``fe80::``. Takie adresy są
        pomijane (nigdy się z nimi nie łączymy), o ile zostaje choć jeden dozwolony. Inne zakazane adresy
        odrzucają cały host.
        """
        out: list[str] = []
        skipped: str | None = None
        for info in infos:
            addr = str(info[4][0])
            ip = ipaddress.ip_address(addr.partition("%")[0])
            if ip.version == 6 and ip.is_link_local:
                skipped = addr
                continue
            self._check_ip(ip, host)
            if addr not in out:
                out.append(addr)
        if skipped and not out:
            raise OutboundDenied("Ten adres sieciowy jest zablokowany.", f"{host}→{skipped}")
        return out

    def precheck(self, url: str) -> None:
        """Sprawdzenie adresu bez DNS (schemat, login w adresie, zablokowane literały IP).
        Pełne sprawdzenie z DNS i tak zachodzi przy połączeniu."""
        self._target(url)

    def validate_url(self, url: str) -> None:
        target = self._target(url)
        if target is None:
            return
        try:
            infos = socket.getaddrinfo(*target, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise OutboundDenied("Nie udało się znaleźć adresu serwera.", target[0]) from exc
        self._check_infos(target[0], infos)

    async def acheck_host(self, host: str, port: int) -> None:
        """Serwer spoza HTTP (broker Kafka, RabbitMQ): te same zasady co dla adresów http (lista dozwolonych,
        literał IP, każdy adres z DNS). Bez przypinania IP, bo biblioteki brokerów łączą się same."""
        world.forbid("network.host", CLOSED_IN_WORLD)
        host = host.strip().strip("[]").lower()
        if not host:
            raise OutboundDenied("Podaj adres serwera.", "")
        if host in {h.lower() for h in self.allow_hosts}:
            return
        try:
            self._check_ip(ipaddress.ip_address(host), host)
            return
        except ValueError:
            pass
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                host, port, proto=socket.IPPROTO_TCP
            )
        except socket.gaierror as exc:
            raise OutboundDenied("Nie udało się znaleźć adresu serwera.", host) from exc
        self._check_infos(host, infos)

    async def aresolve(self, url: str) -> list[str] | None:
        """Rozwiązuje host RAZ i sprawdza politykę; zwraca adresy, pod które wolno się połączyć.

        ``None`` — host jest literałem IP albo jest na liście dozwolonych (nic do przypinania).
        DNS nie blokuje pętli zdarzeń.
        """
        target = self._target(url)
        if target is None:
            return None
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(*target, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise OutboundDenied("Nie udało się znaleźć adresu serwera.", target[0]) from exc
        return self._check_infos(target[0], infos)

    async def avalidate_url(self, url: str) -> None:
        """To samo co ``validate_url``, ale DNS nie blokuje pętli zdarzeń."""
        await self.aresolve(url)


class _LimitedStream(httpx.AsyncByteStream):
    """Twardy limit rozmiaru i czasu odpowiedzi na poziomie transportu (każdy klient)."""

    def __init__(self, inner: httpx.AsyncByteStream, limit: int, max_seconds: float) -> None:
        self.inner = inner
        self.limit = limit
        self.deadline = time.monotonic() + max_seconds

    async def __aiter__(self) -> AsyncIterator[bytes]:
        size = 0
        async for chunk in self.inner:
            size += len(chunk)
            if size > self.limit:
                raise OutboundDenied("Odpowiedź usługi jest zbyt duża.", f"limit {self.limit} B")
            if time.monotonic() > self.deadline:
                raise OutboundDenied("Odpowiedź usługi trwa zbyt długo.", "limit czasu pobierania")
            yield chunk

    async def aclose(self) -> None:
        await self.inner.aclose()


def _pin(request: httpx.Request, ip: str) -> httpx.Request:
    """Kopia żądania skierowana na sprawdzony adres IP; ``Host`` i SNI zostają z nazwy hosta."""
    host = request.url.host
    extensions = dict(request.extensions)
    if request.url.scheme == "https":
        extensions["sni_hostname"] = host  # TLS weryfikuje certyfikat nazwy, nie adresu IP
    return httpx.Request(
        request.method,
        request.url.copy_with(host=ip),
        headers=request.headers,  # zawiera ``Host`` z oryginalnego adresu
        stream=request.stream,
        extensions=extensions,
    )


@lru_cache(maxsize=1)
def default_tls() -> ssl.SSLContext:
    """Jeden kontekst TLS z domyślnymi urzędami. Budowa trwa ponad 0,2 s i zatrzymuje cały węzeł, więc nie robi jej
    każde żądanie."""
    return httpx.create_ssl_context()


class GuardedTransport(httpx.AsyncBaseTransport):
    """Sprawdza politykę przy każdym żądaniu i łączy się dokładnie ze sprawdzonym adresem IP."""

    def __init__(
        self,
        policy: OutboundPolicy,
        inner: httpx.AsyncBaseTransport | None = None,
        max_seconds: float = 120.0,
    ):
        self.policy = policy
        self.inner = inner or httpx.AsyncHTTPTransport(retries=0, verify=default_tls())
        self.max_seconds = max_seconds

    async def _send(self, request: httpx.Request, addresses: list[str] | None) -> httpx.Response:
        if not addresses:
            return await self.inner.handle_async_request(request)
        last: Exception | None = None
        for ip in addresses[:MAX_PINNED_ADDRESSES]:
            try:
                return await self.inner.handle_async_request(_pin(request, ip))
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                last = exc  # nic nie wysłano: spróbuj kolejnego SPRAWDZONEGO adresu
        assert last is not None
        raise last

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        world.forbid("http", CLOSED_IN_WORLD)  # klient utworzony przed wejściem do świata
        addresses = await self.policy.aresolve(str(request.url))
        # bez kompresji: limit rozmiaru liczy bajty z sieci, więc muszą być równe zdekodowanym
        request.headers["Accept-Encoding"] = "identity"
        response = await self._send(request, addresses)
        encoding = response.headers.get("content-encoding", "identity").strip().lower()
        if encoding not in ("", "identity"):
            await response.aclose()
            raise OutboundDenied("Odpowiedź usługi ma nieobsługiwane kodowanie.", encoding[:40])
        if isinstance(response.stream, httpx.AsyncByteStream):
            # nieco powyżej limitu bloków API, by one zgłaszały własny, czytelniejszy błąd
            response.stream = _LimitedStream(
                response.stream, MAX_RESPONSE_BYTES + 64 * 1024, self.max_seconds
            )
        return response

    async def aclose(self) -> None:
        await self.inner.aclose()


class HttpFactory:
    """Implementacja ``HttpPort``: klient z polityką SSRF, bez przekierowań."""

    def __init__(
        self,
        policy: OutboundPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        quiet_http_logs()
        self.policy = policy or OutboundPolicy()
        self._transport = transport  # testy: MockTransport bez sprawdzania DNS

    def transport(
        self, *, allow_local: bool = False, max_seconds: float = 120.0
    ) -> httpx.AsyncBaseTransport:
        """Sam transport z polityką (dla kodu, który składa własnego klienta, np. strumień modelu AI)."""
        world.forbid("http", CLOSED_IN_WORLD)
        policy = replace(self.policy, allow_loopback=True) if allow_local else self.policy
        return self._transport or GuardedTransport(policy, max_seconds=max_seconds)

    def client(
        self, *, timeout: float, allow_local: bool = False, verify: ssl.SSLContext | None = None
    ) -> httpx.AsyncClient:
        """``allow_local``: endpoint skonfigurowany przez integratora (np. lokalny model AI)
        może leżeć na tym samym hoście; metadane chmury i link-local pozostają zablokowane."""
        world.forbid("http", CLOSED_IN_WORLD)
        policy = replace(self.policy, allow_loopback=True) if allow_local else self.policy
        # własny certyfikat CA (np. firmowy IdP) zamiast domyślnego magazynu
        inner = httpx.AsyncHTTPTransport(retries=0, verify=verify) if verify else None
        transport = self._transport or GuardedTransport(
            policy, inner, max_seconds=max(timeout, 1) * 2
        )
        return httpx.AsyncClient(
            transport=transport,
            timeout=httpx.Timeout(timeout),
            follow_redirects=False,
            headers={"User-Agent": "XBPM/0.1"},
        )

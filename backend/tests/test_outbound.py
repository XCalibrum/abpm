# SPDX-License-Identifier: LicenseRef-ABPM
"""Polityka ruchu wychodzącego (SSRF): loopback IPv4 i IPv6 traktowane tak samo."""

from __future__ import annotations

import ipaddress

import pytest

from app.core.outbound import OutboundDenied, OutboundPolicy


@pytest.mark.parametrize("addr", ["127.0.0.1", "::1"])
def test_loopback_is_denied_by_default_and_allowed_when_enabled(addr: str) -> None:
    ip = ipaddress.ip_address(addr)
    with pytest.raises(OutboundDenied):
        OutboundPolicy()._check_ip(ip, "localhost")
    # ::1 ma w Pythonie także is_reserved, mimo to dozwolony loopback musi przejść
    OutboundPolicy(allow_loopback=True)._check_ip(ip, "localhost")


def test_allowed_loopback_does_not_open_metadata_or_link_local() -> None:
    policy = OutboundPolicy(allow_loopback=True)
    for addr in ("169.254.169.254", "fe80::1", "0.0.0.0"):  # noqa: S104 (adres do sprawdzenia, nie bind)
        with pytest.raises(OutboundDenied):
            policy._check_ip(ipaddress.ip_address(addr), "x")


def _infos(*addrs: str) -> list[tuple[object, ...]]:
    return [(None, None, None, "", (a, 80)) for a in addrs]


def test_link_local_ipv6_from_dns_is_skipped_when_a_usable_address_remains() -> None:
    infos = _infos("fe80::97e3:b316:b3a7:67df%15", "192.168.1.18", "fe80::1", "172.27.48.1")
    assert OutboundPolicy()._check_infos("komputer", infos) == ["192.168.1.18", "172.27.48.1"]


def test_only_link_local_or_a_forbidden_address_still_denies_the_host() -> None:
    policy = OutboundPolicy()
    for infos in (
        _infos("fe80::1"),
        _infos("192.168.1.18", "169.254.169.254"),
        _infos("fe80::1", "127.0.0.1"),
    ):
        with pytest.raises(OutboundDenied):
            policy._check_infos("komputer", infos)


def test_shared_address_space_counts_as_private() -> None:
    """100.64.0.0/10 (CGNAT, Tailscale) to sieć wewnętrzna, choć ``ipaddress`` nie uznaje jej za prywatną."""
    ip = ipaddress.ip_address("100.64.1.2")
    OutboundPolicy()._check_ip(ip, "wewn")
    with pytest.raises(OutboundDenied):
        OutboundPolicy(allow_private=False)._check_ip(ip, "wewn")

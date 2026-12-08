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

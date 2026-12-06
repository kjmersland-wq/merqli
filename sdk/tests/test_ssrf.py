from __future__ import annotations

import asyncio
import ipaddress

import pytest

from merqli.scan.ssrf import (
    UnsafeURLError,
    is_public_ip,
    normalize_url,
    parse_target,
    resolve_public,
)
from tests.site_fixtures import FakeResolver


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1",
        "0.0.0.0", "224.0.0.1", "::1", "fe80::1", "fc00::1", "::ffff:127.0.0.1",
        "::ffff:169.254.169.254", "64:ff9b::7f00:1", "2002:7f00:0001::", "fec0::1",
    ],
)  # fmt: skip
def test_non_public_addresses_are_blocked(ip: str) -> None:
    assert not is_public_ip(ipaddress.ip_address(ip))


@pytest.mark.parametrize("ip", ["93.184.216.34", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(ip: str) -> None:
    assert is_public_ip(ipaddress.ip_address(ip))


@pytest.mark.parametrize(
    "url",
    [
        "ftp://acme.test/", "file:///etc/passwd", "gopher://acme.test/", "http://acme.test:8080/",
        "https://acme.test:22/", "https://user:pw@acme.test/", "http://[::1]/", "http://2130706433/",
        "http://0x7f000001/", "http://127.1/", "http:///nohost",
    ],
)  # fmt: skip
def test_unsafe_urls_rejected_or_resolved_private(url: str) -> None:
    async def go() -> None:
        target = parse_target(url)
        await resolve_public(target, FakeResolver({target.host: ["127.0.0.1"]}))

    with pytest.raises(UnsafeURLError):
        asyncio.run(go())


def test_allow_private_is_an_explicit_escape_hatch() -> None:
    target = parse_target("http://127.0.0.1:8123/", allow_private=True)
    assert target.port == 8123


def test_normalize_adds_https() -> None:
    assert normalize_url("acme.test").startswith("https://acme.test")


def test_dns_answer_with_any_private_address_is_refused() -> None:
    async def go() -> None:
        target = parse_target("https://rebind.test/")
        await resolve_public(target, FakeResolver({"rebind.test": ["93.184.216.34", "10.0.0.1"]}))

    with pytest.raises(UnsafeURLError):
        asyncio.run(go())

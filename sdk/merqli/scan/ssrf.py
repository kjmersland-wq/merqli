"""SSRF guard. Every URL (the first one and every redirect hop) goes through here.

Allowed: http/https, ports 80/443 only, no credentials in the URL, and every address the host
resolves to must be public. Rejected ranges include private, loopback, link-local (cloud metadata
169.254.169.254), CGNAT (100.64.0.0/10), multicast, reserved and unspecified addresses, for both
IPv4 and IPv6 (including IPv4-mapped, NAT64 and 6to4 forms).
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
ALLOWED_PORTS = (80, 443)

_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")
_SIXTOFOUR = ipaddress.ip_network("2002::/16")
_TEREDO = ipaddress.ip_network("2001::/32")
_EXTRA_BLOCKED = tuple(
    ipaddress.ip_network(n)
    for n in (
        "100.64.0.0/10",  # CGNAT
        "192.0.0.0/24",  # IETF protocol assignments
        "198.18.0.0/15",  # benchmarking
        "169.254.0.0/16",  # link-local, cloud metadata
        "fec0::/10",  # deprecated site-local
        "fd00:ec2::/32",  # AWS IPv6 metadata
    )
)


class UnsafeURLError(ValueError):
    """The URL is not allowed. ``code`` is a stable machine-readable reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Target:
    url: str
    scheme: str
    host: str
    port: int


def normalize_url(text: str) -> str:
    """Trim and add ``https://`` when no scheme was typed."""
    text = text.strip()
    if not text:
        raise UnsafeURLError("invalid_url", "empty URL")
    if "://" not in text:
        text = "https://" + text
    return text


def is_public_ip(ip: IPAddress) -> bool:
    """True only for globally routable unicast addresses."""
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_public_ip(ip.ipv4_mapped)
        for net in (_NAT64, _NAT64_LOCAL):
            if ip in net:
                if net is _NAT64:
                    return is_public_ip(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
                return False
        if ip in _SIXTOFOUR:
            return is_public_ip(ipaddress.IPv4Address((int(ip) >> 80) & 0xFFFFFFFF))
        if ip in _TEREDO:
            return False
        if ip.is_site_local:
            return False
    if any(ip in net for net in _EXTRA_BLOCKED):
        return False
    return (
        not (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        )
        and ip.is_global
    )


def parse_target(url: str, *, allow_private: bool = False) -> Target:
    """Validate the URL's shape. ``allow_private`` is for local tests only (any port allowed)."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise UnsafeURLError("invalid_url", "malformed URL") from exc
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError("bad_scheme", "only http and https URLs are allowed")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise UnsafeURLError("credentials", "URLs with credentials are not allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeURLError("invalid_url", "URL has no host")
    default = 443 if parts.scheme == "https" else 80
    port = port if port is not None else default
    if not allow_private and port not in ALLOWED_PORTS:
        raise UnsafeURLError("bad_port", "only ports 80 and 443 are allowed")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise UnsafeURLError("invalid_url", "invalid host name") from exc
    return Target(url=url, scheme=parts.scheme, host=host, port=port)


class Resolver(Protocol):
    async def resolve(self, host: str, port: int) -> list[str]:
        """All addresses for ``host`` as strings."""
        ...


class SystemResolver:
    """Resolve with the operating system (CLI, tests, a VPS). Not available in Workers."""

    async def resolve(self, host: str, port: int) -> list[str]:
        loop = asyncio.get_running_loop()
        try:
            infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise UnsafeURLError("dns_failed", f"could not resolve {host}") from exc
        return sorted({str(info[4][0]).split("%")[0] for info in infos})


async def resolve_public(
    target: Target, resolver: Resolver, *, allow_private: bool = False
) -> list[str]:
    """Resolve ``target.host`` and require every address to be public. Returns the addresses."""
    try:
        literal: IPAddress | None = ipaddress.ip_address(target.host)
    except ValueError:
        literal = None
    addresses = [str(literal)] if literal else await resolver.resolve(target.host, target.port)
    if not addresses:
        raise UnsafeURLError("dns_failed", f"could not resolve {target.host}")
    if allow_private:
        return addresses
    for text in addresses:
        try:
            ip = ipaddress.ip_address(text)
        except ValueError as exc:
            raise UnsafeURLError("blocked_address", "unusable address") from exc
        if not is_public_ip(ip):
            raise UnsafeURLError("blocked_address", "the host resolves to a non-public address")
    return addresses

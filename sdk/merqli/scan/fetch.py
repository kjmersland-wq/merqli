"""Bounded, SSRF-safe page fetching: manual redirects, size cap, shared time budget, no cookies."""

from __future__ import annotations

import asyncio
import ipaddress
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpx

from merqli.scan.ssrf import (
    Resolver,
    SystemResolver,
    UnsafeURLError,
    parse_target,
    resolve_public,
)

USER_AGENT = "Merqli-ReadinessCheck/1.0 (+https://merqli.com/bot)"
MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5
TOTAL_BUDGET_SECONDS = 8.0
_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

CHALLENGE_MARKERS = (
    "just a moment",
    "cf-chl",
    "challenge-platform",
    "attention required! | cloudflare",
    "vercel security checkpoint",
    "_vercel_security",
    "checking your browser",
    "enable javascript and cookies to continue",
    "verify you are human",
    "captcha",
    "access denied",
)


class Deadline:
    """A monotonic deadline shared by every request of one scan."""

    def __init__(self, seconds: float = TOTAL_BUDGET_SECONDS) -> None:
        self._end = time.monotonic() + seconds

    def remaining(self) -> float:
        return max(0.0, self._end - time.monotonic())


class FetchError(Exception):
    """Fetching failed. ``code``: ``timeout|connect|tls|too_many_redirects|unsafe|http``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    headers: dict[str, str]
    text: str
    elapsed_ms: int
    truncated: bool = False
    redirects: list[str] = field(default_factory=list)

    @property
    def challenge(self) -> bool:
        if self.headers.get("cf-mitigated", "").lower() == "challenge":
            return True
        head = self.text[:20000].lower()
        suspicious = self.status in (401, 403, 429, 503) or len(self.text) < 20000
        return suspicious and any(marker in head for marker in CHALLENGE_MARKERS)


class Fetcher:
    """GET pages. Inject ``transport`` and ``resolver`` to run offline (tests) or in Workers."""

    def __init__(
        self,
        *,
        deadline: Deadline | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: Resolver | None = None,
        allow_private: bool = False,
        pin_ip: bool | None = None,
        max_bytes: int = MAX_BYTES,
        max_redirects: int = MAX_REDIRECTS,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.deadline = deadline or Deadline()
        self._resolver: Resolver = resolver or SystemResolver()
        self._allow_private = allow_private
        # Pin the connection to the address we validated (defeats DNS rebinding). Only possible
        # when we open the sockets ourselves, i.e. no injected transport.
        self._pin = (transport is None and resolver is None) if pin_ip is None else pin_ip
        self._max_bytes = max_bytes
        self._max_redirects = max_redirects
        self._client = httpx.AsyncClient(
            transport=transport,
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": user_agent, "Accept": "text/html,application/xhtml+xml"},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get(self, url: str) -> FetchResult:
        started = time.monotonic()
        redirects: list[str] = []
        current = url
        for _ in range(self._max_redirects + 1):
            target = parse_target(current, allow_private=self._allow_private)
            addresses = await resolve_public(
                target, self._resolver, allow_private=self._allow_private
            )
            status, headers, text, truncated = await self._once(current, target.host, addresses[0])
            location = headers.get("location")
            if status in _REDIRECT_STATUSES and location:
                current = urljoin(current, location)
                redirects.append(current)
                continue
            return FetchResult(
                url=url,
                final_url=current,
                status=status,
                headers=headers,
                text=text,
                elapsed_ms=int((time.monotonic() - started) * 1000),
                truncated=truncated,
                redirects=redirects,
            )
        raise FetchError("too_many_redirects", f"more than {self._max_redirects} redirects")

    async def _once(
        self, url: str, host: str, address: str
    ) -> tuple[int, dict[str, str], str, bool]:
        remaining = self.deadline.remaining()
        if remaining <= 0:
            raise FetchError("timeout", "time budget exhausted")
        request_url = url
        extensions: dict[str, object] = {}
        headers: dict[str, str] = {}
        if self._pin:
            parts = httpx.URL(url)
            ip_host = f"[{address}]" if ipaddress.ip_address(address).version == 6 else address
            request_url = str(parts.copy_with(host=ip_host))
            headers["Host"] = parts.netloc.decode("ascii")
            extensions["sni_hostname"] = host
        try:
            async with asyncio.timeout(remaining):
                request = self._client.build_request(
                    "GET", request_url, headers=headers, extensions=extensions
                )
                response = await self._client.send(request, stream=True)
                try:
                    chunks: list[bytes] = []
                    size = 0
                    truncated = False
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > self._max_bytes:
                            chunks.append(chunk[: len(chunk) - (size - self._max_bytes)])
                            truncated = True
                            break
                        chunks.append(chunk)
                finally:
                    await response.aclose()
        except TimeoutError as exc:
            raise FetchError("timeout", "the site did not answer in time") from exc
        except httpx.ConnectError as exc:
            raise FetchError("connect", "could not connect to the site") from exc
        except httpx.TransportError as exc:
            raise FetchError("http", f"transport error: {type(exc).__name__}") from exc
        finally:
            self._client.cookies.clear()  # no cookies are kept between requests
        body = b"".join(chunks)
        encoding = response.encoding or "utf-8"
        try:
            text = body.decode(encoding, errors="replace")
        except LookupError:
            text = body.decode("utf-8", errors="replace")
        lowered = {k.lower(): v for k, v in response.headers.items()}
        return response.status_code, lowered, text, truncated


__all__ = [
    "CHALLENGE_MARKERS",
    "USER_AGENT",
    "Deadline",
    "FetchError",
    "FetchResult",
    "Fetcher",
    "UnsafeURLError",
]

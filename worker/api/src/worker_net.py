"""Network pieces that only exist inside a Worker: a DNS-over-HTTPS resolver and a fetch transport.

Workers have no ``getaddrinfo`` and no sockets, so the scanner's defaults cannot be used there.
UNVERIFIED: written against the Pyodide ``js`` bridge; it could not be run in the build sandbox
(see docs/DEPLOY.md). Cloudflare's own ``fetch`` also refuses private and loopback addresses, which
is a second line of defence behind ``merqli.scan.ssrf``.
"""

from __future__ import annotations

import httpx

DOH = "https://cloudflare-dns.com/dns-query"


class DohResolver:
    """Resolve A and AAAA records over DNS-over-HTTPS. ``fetch`` is injected for tests."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._client = client or httpx.AsyncClient(timeout=3.0, trust_env=False)

    async def resolve(self, host: str, port: int) -> list[str]:
        addresses: list[str] = []
        for rtype in ("A", "AAAA"):
            response = await self._client.get(
                DOH,
                params={"name": host, "type": rtype},
                headers={"accept": "application/dns-json"},
            )
            if response.status_code != 200:
                continue
            for answer in response.json().get("Answer", []):
                if answer.get("type") in (1, 28) and isinstance(answer.get("data"), str):
                    addresses.append(answer["data"])
        return addresses


class WorkerFetchTransport(httpx.AsyncBaseTransport):
    """Send httpx requests through the Workers runtime ``fetch`` (redirects stay manual)."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        import js  # type: ignore[import-not-found]  # only importable inside Pyodide
        from pyodide.ffi import to_js  # type: ignore[import-not-found]

        init = to_js(
            {
                "method": request.method,
                "headers": dict(request.headers),
                "redirect": "manual",
            },
            dict_converter=js.Object.fromEntries,
        )
        response = await js.fetch(str(request.url), init)
        body = bytes((await response.arrayBuffer()).to_py())
        headers = [(k, v) for k, v in response.headers.entries()]
        return httpx.Response(response.status, headers=headers, content=body, request=request)

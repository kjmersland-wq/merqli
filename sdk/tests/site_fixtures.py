"""Offline fake websites for the scanner tests: an httpx MockTransport plus a fake resolver."""

from __future__ import annotations

import httpx

Site = dict[str, tuple[int, str]]


class FakeResolver:
    def __init__(self, mapping: dict[str, list[str]] | None = None) -> None:
        self.mapping = mapping or {}
        self.calls: list[str] = []

    async def resolve(self, host: str, port: int) -> list[str]:
        self.calls.append(host)
        return self.mapping.get(host, ["93.184.216.34"])


def transport_for(sites: dict[str, Site]) -> httpx.MockTransport:
    """``sites`` maps host -> {path: (status, html)}. A string starting with ``->`` redirects."""

    def handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        site = sites.get(host)
        if site is None:
            raise httpx.ConnectError("no such host", request=request)
        path = request.url.path or "/"
        status, body = site.get(path, (404, "<html><body>Not found</body></html>"))
        if body.startswith("->"):
            return httpx.Response(status, headers={"location": body[2:]})
        headers = {"content-type": "text/html; charset=utf-8"}
        if status == 403 and "Just a moment" in body:
            headers["cf-mitigated"] = "challenge"
        return httpx.Response(status, headers=headers, text=body)

    return httpx.MockTransport(handler)


def page(title: str, body: str, *, lang: str = "en", desc: str = "") -> str:
    meta = f'<meta name="description" content="{desc}">' if desc else ""
    return (
        f'<!doctype html><html lang="{lang}"><head><title>{title}</title>{meta}</head>'
        f"<body>{body}</body></html>"
    )


LONG = (
    "This document sets out how we work with you, what we collect, how long we keep it and what "
    "you can expect from us at every step. We have written it in plain language so that it is "
    "easy to read and easy to act on, and we update it whenever our practice changes. "
)

NAV = (
    '<nav><a href="/pricing">Pricing</a><a href="/terms">Terms</a><a href="/privacy">Privacy</a>'
    '<a href="/refund">Refunds</a><a href="/contact">Contact</a></nav>'
)

HOME = page(
    "Acme Notes - fast notes for teams",
    NAV
    + "<h1>Acme Notes</h1><p>"
    + "Acme Notes is a writing app that keeps your team's notes in sync across devices. " * 4
    + "</p><p>Plans start at $29 USD per year.</p>"
    '<a href="mailto:support@acme.test">support@acme.test</a>',
    desc="Acme Notes keeps your team's notes in sync across every device you own.",
)

PERFECT: Site = {
    "/": (200, HOME),
    "/pricing": (
        200,
        page("Pricing", "<h1>Pricing</h1><p>Pro plan: $29 USD per year. " + LONG * 2),
    ),
    "/terms": (
        200,
        page(
            "Terms of Service",
            "<h1>Terms of Service</h1><p>These terms are an agreement between you and Acme AS. "
            "Our order process is conducted by our online reseller and Merchant of Record, "
            "Paddle.com Market Limited. " + LONG * 3,
        ),
    ),
    "/privacy": (200, page("Privacy Policy", "<h1>Privacy Policy</h1><p>" + LONG * 3)),
    "/refund": (
        200,
        page(
            "Refund Policy",
            "<h1>Refund Policy</h1><p>You can request a refund within 30 days of purchase. "
            + LONG * 2,
        ),
    ),
    "/contact": (
        200,
        page("Contact", '<h1>Contact</h1><a href="mailto:support@acme.test">Email</a>'),
    ),
}

NO_REFUND: Site = {k: v for k, v in PERFECT.items() if k != "/refund"}

SPA_SHELL: Site = {
    "/": (
        200,
        '<!doctype html><html><head><title>App</title></head><body><div id="root"></div>'
        '<script src="/app.js"></script></body></html>',
    ),
}

PARKED: Site = {
    "/": (
        200,
        page("example.test", "<h1>Coming soon</h1><p>This domain is parked. Check back later.</p>"),
    )
}

CHALLENGE: Site = {
    "/": (
        403,
        "<html><head><title>Just a moment...</title></head><body>Checking your browser "
        "before accessing. Enable JavaScript and cookies to continue.</body></html>",
    )
}

LOREM_PRIVACY: Site = {
    **PERFECT,
    "/privacy": (
        200,
        page(
            "Privacy Policy",
            "<h1>Privacy Policy</h1><p>Lorem ipsum dolor sit amet, consectetur adipiscing elit. "
            + LONG * 2,
        ),
    ),
}

NORWEGIAN: Site = {
    "/": (
        200,
        page(
            "Notatbok - enkle notater",
            '<nav><a href="/vilkar">Vilkår</a><a href="/personvern">Personvern</a>'
            '<a href="/angrerett">Angrerett</a><a href="/kontakt">Kontakt</a></nav>'
            "<h1>Notatbok</h1><p>"
            + "Notatbok holder notatene dine samlet på alle enheter. "
            * 5
            + "</p><p>Pris: 290 kr per år.</p>"
            '<a href="mailto:hei@notatbok.test">hei@notatbok.test</a>',
            lang="nb",
            desc="Notatbok holder notatene dine samlet og trygge på alle enhetene dine.",
        ),
    ),
    "/vilkar": (
        200,
        page(
            "Vilkår",
            "<h1>Vilkår</h1><p>Disse vilkårene gjelder mellom deg og Notatbok AS. " + LONG * 3,
            lang="nb",
        ),
    ),
    "/personvern": (
        200,
        page(
            "Personvern",
            "<h1>Personvern</h1><p>Vi behandler personopplysninger. " + LONG * 3,
            lang="nb",
        ),
    ),
    "/angrerett": (
        200,
        page(
            "Angrerett",
            "<h1>Angrerett og refusjon</h1><p>Du har angrerett i 14 dager etter kjøp. " + LONG * 2,
            lang="nb",
        ),
    ),
    "/kontakt": (
        200,
        page("Kontakt", '<a href="mailto:hei@notatbok.test">Kontakt oss</a>', lang="nb"),
    ),
}

POLISH: Site = {
    "/": (
        200,
        page(
            "Notatnik - proste notatki",
            '<nav><a href="/regulamin">Regulamin</a><a href="/polityka-prywatnosci">Prywatność</a>'
            '<a href="/zwroty">Zwroty</a><a href="/kontakt">Kontakt</a></nav>'
            "<h1>Notatnik</h1><p>"
            + "Notatnik synchronizuje twoje notatki na wszystkich urządzeniach. "
            * 4
            + "</p><p>Cena: 49 zł rocznie.</p>"
            '<a href="mailto:pomoc@notatnik.test">pomoc@notatnik.test</a>',
            lang="pl",
            desc="Notatnik synchronizuje twoje notatki na wszystkich twoich urządzeniach.",
        ),
    ),
    "/regulamin": (
        200,
        page(
            "Regulamin",
            "<h1>Regulamin</h1><p>Regulamin określa warunki. Notatnik sp. z o.o. " + LONG * 3,
            lang="pl",
        ),
    ),
    "/polityka-prywatnosci": (
        200,
        page(
            "Polityka prywatności",
            "<h1>Polityka prywatności</h1><p>Dane osobowe. " + LONG * 3,
            lang="pl",
        ),
    ),
    "/zwroty": (
        200,
        page(
            "Zwroty",
            "<h1>Zwroty</h1><p>Zwrot pieniędzy w ciągu 14 dni od zakupu. " + LONG * 2,
            lang="pl",
        ),
    ),
    "/kontakt": (
        200,
        page("Kontakt", '<a href="mailto:pomoc@notatnik.test">Napisz</a>', lang="pl"),
    ),
}

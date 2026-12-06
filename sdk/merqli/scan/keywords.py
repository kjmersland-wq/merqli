"""Heuristic vocabularies (EN plus nb, pl, de). Provider-agnostic."""

from __future__ import annotations

import re

KINDS = ("terms", "privacy", "refund", "pricing", "contact")

# Words in a link's path or text that suggest a page kind.
LINK_WORDS: dict[str, tuple[str, ...]] = {
    "terms": ("terms", "tos", "conditions", "vilkar", "vilkår", "regulamin", "agb", "legal"),
    "privacy": ("privacy", "personvern", "polityka-prywatnosci", "prywatno", "datenschutz", "gdpr"),
    "refund": (
        "refund",
        "return",
        "cancellation",
        "cancel",
        "angrerett",
        "retur",
        "avbestill",
        "zwrot",
        "reklamac",
        "widerruf",
        "rueckgabe",
        "rückgabe",
    ),
    "pricing": ("pricing", "price", "plans", "priser", "pris", "cennik", "preise", "buy"),
    "contact": ("contact", "kontakt", "impressum", "support", "help"),
}

# Common paths tried when the site does not link the page, English first then the page language.
COMMON_PATHS: dict[str, dict[str, tuple[str, ...]]] = {
    "terms": {
        "en": ("/terms", "/tos", "/legal", "/terms-of-service"),
        "nb": ("/vilkar", "/vilkaar"),
        "pl": ("/regulamin",),
        "de": ("/agb",),
    },
    "privacy": {
        "en": ("/privacy", "/privacy-policy"),
        "nb": ("/personvern",),
        "pl": ("/polityka-prywatnosci",),
        "de": ("/datenschutz",),
    },
    "refund": {
        "en": ("/refund", "/refunds", "/cancellation", "/refund-policy"),
        "nb": ("/angrerett",),
        "pl": ("/zwroty",),
        "de": ("/widerruf",),
    },
    "pricing": {
        "en": ("/pricing",),
        "nb": ("/priser",),
        "pl": ("/cennik",),
        "de": ("/preise",),
    },
    "contact": {
        "en": ("/contact",),
        "nb": ("/kontakt",),
        "pl": ("/kontakt",),
        "de": ("/kontakt", "/impressum"),
    },
}

# Words that must appear in the page itself for it to count as that kind of page.
CONTENT_WORDS: dict[str, tuple[str, ...]] = {
    "terms": (
        "terms", "conditions", "agreement", "vilkår", "betingelser", "regulamin", "warunki",
        "nutzungsbedingungen", "geschäftsbedingungen", "agb",
    ),
    "privacy": (
        "privacy", "personvern", "personopplysninger", "prywatno", "dane osobowe",
        "datenschutz", "gdpr", "personal data",
    ),
    "refund": (
        "refund", "money back", "money-back", "return", "cancel", "angrerett", "retur",
        "avbestill", "tilbakebet", "zwrot", "odstąpienia", "reklamac", "widerruf",
        "rückgabe", "stornier", "kündig",
    ),
}  # fmt: skip

NO_REFUND_PHRASES = (
    "all sales are final", "no refunds", "non-refundable", "non refundable",
    "ingen refusjon", "ingen retur", "brak zwrotów", "keine rückerstattung",
)  # fmt: skip

PARKED_PHRASES = (
    "coming soon", "under construction", "this domain is for sale", "domain is parked",
    "buy this domain", "launching soon", "default web server page", "welcome to nginx",
    "site not published", "kommer snart", "under utvikling", "wkrótce", "strona w budowie",
    "demnächst", "in kürze verfügbar", "domain parking",
)  # fmt: skip

FREE_HOSTING_SUFFIXES = (
    "vercel.app", "netlify.app", "github.io", "gitlab.io", "pages.dev", "workers.dev",
    "onrender.com", "herokuapp.com", "web.app", "firebaseapp.com", "glitch.me", "replit.app",
    "replit.dev", "fly.dev", "railway.app", "notion.site", "notion.so", "carrd.co",
    "wixsite.com", "webflow.io", "framer.app", "framer.website", "gumroad.com", "payhip.com",
    "whop.com", "github.com", "gitlab.com", "linktr.ee", "sites.google.com", "instagram.com",
    "facebook.com", "x.com", "twitter.com", "linkedin.com", "tiktok.com", "youtube.com",
)  # fmt: skip

FREE_MAIL = (
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
    "icloud.com", "proton.me", "protonmail.com", "gmx.com", "wp.pl", "o2.pl", "onet.pl",
)  # fmt: skip

PLACEHOLDER = re.compile(
    r"lorem ipsum|\[\s*(?:your\s+)?company(?:\s+name)?\s*\]|\[\s*(?:insert|your|enter)[^\]]{0,40}\]"
    r"|\byour company\b|\byour-company\b|company name here|\byourdomain\.com\b",
    re.IGNORECASE,
)

_CODE = r"(?<![A-Za-z])(?:USD|EUR|GBP|NOK|SEK|DKK|PLN|CHF|CAD|AUD|CZK)(?![A-Za-z])"
_CUR = rf"(?:[$€£]|{_CODE}|kr\.?|zł|Kč)"
_NUM = r"\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?"
PRICE = re.compile(rf"{_CUR}\s?{_NUM}|(?<![\w.,]){_NUM}\s?{_CUR}")
UNAMBIGUOUS_CURRENCY = re.compile(
    r"[€£]|zł|Kč|(?<![A-Za-z])(?:USD|EUR|GBP|NOK|SEK|DKK|PLN|CHF|CAD|AUD|CZK)(?![A-Za-z])"
)

LEGAL_SUFFIX = re.compile(
    r"\b(?:Ltd\.?|Limited|LLC|L\.L\.C\.|Inc\.?|Corp\.?|GmbH|UG|AS|ASA|ApS|AB|B\.V\.|S\.A\.|"
    r"Sp\.\s?z\s?o\.\s?o\.|s\.r\.o\.|OÜ|Oy|Pty)(?=[\s.,;)]|$)"
)
OPERATOR_PHRASE = re.compile(
    r"(?:operated by|owned by|provided by|drives av|eies av|prowadzony przez|betrieben von)"
    r"\s+[A-ZÆØÅŁŚŻ][\w'\u2019.-]+(?:\s+[A-ZÆØÅŁŚŻ][\w'\u2019.-]+)+",
)
REFUND_DAYS = re.compile(
    r"(\d{1,3})\s*[- ]?\s*(?:days?|dag\w*|dni|dniow\w*|tage\w*|jours?)\b", re.I
)

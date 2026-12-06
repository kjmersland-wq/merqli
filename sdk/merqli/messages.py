"""Localized message lookup shared by ``match``, ``scan`` and the CLI.

Catalogs live in ``merqli/data/messages.<lang>.json`` and are also imported by the web app, so
there is one copy of every reason, check and fix string. Missing keys fall back to English, then to
the key itself (visible, never a crash).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from types import MappingProxyType
from typing import Any

from merqli.money import Money

LANGS = ("en", "no", "pl", "sv", "de")


def normalize_lang(code: str | None) -> str:
    """``de_DE.UTF-8`` -> ``de``; ``nb``/``nn``/``no`` -> ``no``; anything unknown -> ``en``."""
    primary = (code or "").lower().replace("_", "-").split(".")[0].split("-")[0]
    if primary in ("nb", "nn", "no"):
        return "no"
    return primary if primary in LANGS else "en"


@lru_cache(maxsize=len(LANGS))
def catalog(lang: str) -> MappingProxyType[str, str]:
    lang = normalize_lang(lang)
    text = (resources.files("merqli") / "data" / f"messages.{lang}.json").read_text("utf-8")
    data: dict[str, str] = json.loads(text)
    return MappingProxyType(data)


_MONEY = re.compile(r"money:(-?\d+):([a-z]{3})")


def _format_param(lang: str, value: str) -> str:
    """``money:<minor>:<cur>`` is formatted per language; ``t:<key>`` is translated."""
    if value.startswith("t:"):
        return render(lang, value[2:])
    found = _MONEY.fullmatch(value)
    if found:
        return Money(amount=int(found.group(1)), currency=found.group(2)).format(lang)
    return value


def render(lang: str, key: str, params: dict[str, Any] | None = None) -> str:
    lang = normalize_lang(lang)
    text = catalog(lang).get(key) or catalog("en").get(key) or key
    for name, value in (params or {}).items():
        text = text.replace("{" + name + "}", _format_param(lang, str(value)))
    return text

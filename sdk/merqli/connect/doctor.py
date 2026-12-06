"""``merqli doctor``: re-verify everything, read-only. Exit non-zero on red.

Each check is ``pass | warn | fail | unknown`` with a message key for its title and one for a
one-line fix (``doctor.<id>.title`` and ``doctor.<id>.fix``). Only an unsigned probe is ever sent
to your URL, with an empty body, never real data.
"""

from __future__ import annotations

import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx

from merqli.connect import keys
from merqli.connect.engine import validate_public_url
from merqli.connect.model import HANDLED_EVENTS, Mode
from merqli.connect.registry import OpsFactory
from merqli.connect.state import get_objects
from merqli.entitlements import SqliteEntitlementStore
from merqli.envfile import setting
from merqli.errors import AuthError, MerqliError
from merqli.match.data import Provider
from merqli.testing import testing_mapper
from merqli.testing_events import build_payload

__all__ = ["DoctorCheck", "badge_svg", "healthy", "http_probe", "run_doctor"]

Status = Literal["pass", "warn", "fail", "unknown"]
Probe = Callable[[str], int | None]


@dataclass(frozen=True)
class DoctorCheck:
    id: str
    status: Status
    params: dict[str, str] = field(default_factory=dict)

    @property
    def title_key(self) -> str:
        return f"doctor.{self.id}.title"

    @property
    def fix_key(self) -> str | None:
        return None if self.status == "pass" else f"doctor.{self.id}.fix"


def http_probe(url: str) -> int | None:
    """POST an empty, unsigned body. A receiver that checks signatures answers 400 or 401."""
    try:
        return httpx.post(url, content=b"{}", timeout=10, follow_redirects=False).status_code
    except httpx.HTTPError:
        return None


def healthy(checks: list[DoctorCheck]) -> bool:
    return all(c.status != "fail" for c in checks)


def run_doctor(
    root: Path,
    provider: Provider,
    *,
    mode: Mode = "test",
    factory: OpsFactory | None = None,
    key: str | None = None,
    client: httpx.Client | None = None,
    probe: Probe = http_probe,
    allow_private_url: bool = False,
) -> list[DoctorCheck]:
    out: list[DoctorCheck] = []
    saved = get_objects(root, provider.id, mode)
    api_key = key or setting(keys.env_name(provider.id, mode), root / ".env")

    # key present / valid / right mode
    if factory is not None:
        out.append(DoctorCheck("key_present", "pass" if api_key else "fail"))
    else:
        out.append(DoctorCheck("key_present", "unknown"))
    ops = factory(api_key, mode, client) if factory and api_key else None
    if ops is None:
        out.append(DoctorCheck("key_valid", "unknown"))
    else:
        try:
            ops.verify_key()
            out.append(DoctorCheck("key_valid", "pass"))
        except AuthError:
            out.append(DoctorCheck("key_valid", "fail"))
            ops = None  # nothing else can be read without a working key
        except MerqliError:
            out.append(DoctorCheck("key_valid", "warn"))
    if api_key:
        try:
            note = keys.check_key_mode(provider, api_key, mode, allow_unrestricted=True)
            out.append(DoctorCheck("mode_matches", "unknown" if note else "pass"))
        except keys.KeyRefused:
            out.append(DoctorCheck("mode_matches", "fail"))
    else:
        out.append(DoctorCheck("mode_matches", "unknown"))

    # product and webhook
    pid, wid = saved.get("product_id"), saved.get("webhook_id")
    try:
        if ops is None:
            out.append(DoctorCheck("product", "unknown"))
            out.append(DoctorCheck("webhook", "unknown"))
        else:
            out.append(
                DoctorCheck("product", "pass" if pid and ops.product_exists(pid) else "fail")
            )
            info = ops.webhook_info(wid) if wid else None
            if info is None:
                out.append(DoctorCheck("webhook", "fail", {"why": "missing"}))
            elif not info.enabled:
                out.append(DoctorCheck("webhook", "fail", {"why": "disabled"}))
            elif not set(HANDLED_EVENTS) <= set(info.events) and info.events != ("*",):
                missing = ", ".join(sorted(set(HANDLED_EVENTS) - set(info.events)))
                out.append(DoctorCheck("webhook", "warn", {"why": "events", "missing": missing}))
            else:
                out.append(DoctorCheck("webhook", "pass"))
    except MerqliError:
        out.append(DoctorCheck("webhook", "warn", {"why": "read_failed"}))

    # public URL
    url = saved.get("webhook_url")
    if not url:
        out.append(DoctorCheck("url_https", "unknown"))
        out.append(DoctorCheck("url_reachable", "unknown"))
    else:
        bad = validate_public_url(url, allow_private=allow_private_url)
        out.append(DoctorCheck("url_https", "fail" if bad else "pass"))
        code = probe(url)
        if code is None:
            tunnel = "trycloudflare.com" in url
            out.append(
                DoctorCheck("url_reachable", "fail", {"why": "tunnel" if tunnel else "unreachable"})
            )
        elif code in (400, 401, 403):
            out.append(DoctorCheck("url_reachable", "pass"))
        elif 200 <= code < 300:
            out.append(DoctorCheck("url_reachable", "fail", {"why": "accepts_unsigned"}))
        else:
            out.append(DoctorCheck("url_reachable", "warn", {"why": str(code)}))

    # local files
    has_secret = bool(setting(keys.env_name(provider.id, mode, "WEBHOOK_SECRET"), root / ".env"))
    out.append(DoctorCheck("secret_present", "pass" if has_secret else "fail"))
    env = root / ".env"
    ignore = root / ".gitignore"
    ignored = ignore.is_file() and ".env" in {
        x.strip() for x in ignore.read_text("utf-8").splitlines()
    }
    private = env.is_file() and not (env.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO))
    out.append(
        DoctorCheck("env_files", "pass" if ignored and (private or not env.exists()) else "fail")
    )
    has_route = any(
        (root / "billing" / name).is_file() for name in ("routes.py", "views.py", "webhook.py")
    )
    out.append(DoctorCheck("route", "pass" if has_route else "warn"))

    # entitlement round-trip with the testing provider (in memory)
    store = SqliteEntitlementStore(":memory:")
    event = testing_mapper(
        build_payload(
            "checkout.completed", "evt_doctor", 1_800_000_000, id="chk_d", customer_id="c"
        )
    )
    out.append(
        DoctorCheck(
            "roundtrip", "pass" if store.apply(event) == "granted" and store.has("c") else "fail"
        )
    )

    verified = saved.get("last_verified")
    out.append(
        DoctorCheck(
            "last_verified", "pass" if verified else "unknown", {"at": str(verified or "-")}
        )
    )
    return out


def badge_svg(checks: list[DoctorCheck], *, on: datetime | None = None) -> str:
    """A small static SVG, generated locally. No network."""
    ok = healthy(checks)
    when = (on or datetime.now(UTC)).strftime("%Y-%m-%d")
    label = "Billing: healthy" if ok else "Billing: needs attention"
    colour = "#0F766E" if ok else "#B42318"
    width = 232
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="28" role="img" '
        f'aria-label="{label}, checked {when}"><title>{label}, checked {when}</title>'
        f'<rect width="{width}" height="28" rx="8" fill="#F7F4EE" stroke="#E2DDD1"/>'
        f'<circle cx="16" cy="14" r="5" fill="{colour}"/>'
        f'<text x="30" y="19" font-family="Inter, sans-serif" font-size="12" fill="#14161A">'
        f"{label} &#183; {when}</text></svg>\n"
    )

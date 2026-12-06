"""MCP tools for the offline onboarding commands. Thin: each calls ``merqli.core.offline``.

Output is plain data and never contains a secret or a file body. The server that registers these
(stdio, Claude Code / Cursor / Windsurf / Codex config) is Milestone 9.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from merqli.core import offline
from merqli.init import InitOptions

__all__ = ["merqli_init_plan", "merqli_listen_status", "merqli_simulate"]


def merqli_init_plan(
    path: str = ".",
    framework: str | None = None,
    seller_of_record: str = "provider",
    billing: str = "both",
    licenses: bool = False,
) -> dict[str, Any]:
    """What ``merqli init`` would do in ``path``, as data. Writes nothing."""
    options = InitOptions(
        framework=framework,
        seller_of_record=seller_of_record,  # type: ignore[arg-type]
        billing=billing,  # type: ignore[arg-type]
        licenses=licenses,
    )
    return offline.init_plan(Path(path), options).as_dict()


def merqli_simulate(
    scenario: str = "purchase", path: str = ".", url: str | None = None
) -> dict[str, Any]:
    """Run a simulate scenario against the project's webhook route; returns the checklist."""
    try:
        target = offline.resolve_target(Path(path), url=url)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if target is None:
        return {"ok": False, "error": "no webhook secret: run merqli init first"}
    try:
        results = offline.simulate(target, scenario)
    except KeyError:
        return {
            "ok": False,
            "error": f"unknown scenario {scenario!r}",
            "scenarios": list(offline.SCENARIOS),
        }
    flat = [c for checks in results.values() for c in checks]
    return {
        "ok": all(c.ok is not False for c in flat),
        "url": target.url,
        "scenarios": {
            name: [{"label": c.label, "ok": c.ok, "detail": c.detail} for c in checks]
            for name, checks in results.items()
        },
    }


def merqli_listen_status(port: int = 8787) -> dict[str, Any]:
    """Whether ``merqli listen`` (or anything) is accepting connections on 127.0.0.1:``port``."""
    return offline.listen_status(port)

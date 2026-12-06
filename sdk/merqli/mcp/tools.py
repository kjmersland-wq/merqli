"""MCP tools for the offline onboarding commands. Thin: each calls ``merqli.core.offline``.

Output is plain data and never contains a secret or a file body. The server that registers these
(stdio, Claude Code / Cursor / Windsurf / Codex config) is Milestone 9.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from merqli.core import offline
from merqli.init import InitOptions

__all__ = [
    "merqli_connect_plan",
    "merqli_doctor",
    "merqli_golive_plan",
    "merqli_init_plan",
    "merqli_listen_status",
    "merqli_simulate",
]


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


def _run_in_terminal(command: str, reason: str) -> dict[str, Any]:
    return {"ok": False, "run_in_terminal": command, "reason": reason}


def merqli_connect_plan(provider: str, mode: str = "test", path: str = ".") -> dict[str, Any]:
    """The connect plan as data: which steps Merqli does, which you do, with verified links.

    Anything that writes or needs a key is done in your terminal: run ``merqli connect <provider>``.
    """
    from merqli.connect import has_ops
    from merqli.connect import plan as connect_plan
    from merqli.connect.model import Mode
    from merqli.init import load_answers, load_state
    from merqli.match.data import load_provider_data

    try:
        data = load_provider_data().get(provider)
    except KeyError:
        return {"ok": False, "error": f"unknown provider {provider!r}"}
    if data.connect is None or mode not in ("test", "live"):
        return {"ok": False, "error": "no connect data for this provider or mode"}
    root = Path(path)
    narrowed: Mode = "live" if mode == "live" else "test"
    steps = connect_plan(
        data, narrowed, load_answers(root), load_state(root), has_ops=has_ops(provider)
    )
    return {
        "ok": True,
        "provider": provider,
        "mode": mode,
        "steps": [
            {"id": s.id, "kind": s.kind, "link": s.link, "minutes": s.est_minutes, "found": s.found}
            for s in steps
        ],
        **_run_in_terminal(
            f"merqli connect {provider}", "Keys are entered in your terminal, never through MCP."
        ),
    }


def merqli_doctor(provider: str, mode: str = "test", path: str = ".") -> dict[str, Any]:
    """Read-only health checks using keys already in your environment. Returns the checklist."""
    from merqli.connect import healthy, ops_factory, run_doctor
    from merqli.match.data import load_provider_data

    try:
        data = load_provider_data().get(provider)
    except KeyError:
        return {"ok": False, "error": f"unknown provider {provider!r}"}
    if data.connect is None or mode not in ("test", "live"):
        return {"ok": False, "error": "no connect data for this provider or mode"}
    checks = run_doctor(
        Path(path), data, mode="live" if mode == "live" else "test", factory=ops_factory(provider)
    )
    return {
        "ok": healthy(checks),
        "checks": [{"id": c.id, "status": c.status, "params": c.params} for c in checks],
    }


def merqli_golive_plan(provider: str, url: str | None = None) -> dict[str, Any]:
    """What ``merqli golive`` would do. A dry run only: going live happens in your terminal."""
    from merqli.connect import golive_plan
    from merqli.match.data import load_provider_data

    try:
        data = load_provider_data().get(provider)
    except KeyError:
        return {"ok": False, "error": f"unknown provider {provider!r}"}
    if data.connect is None:
        return {"ok": False, "error": "no connect data for this provider"}
    gp = golive_plan(data, url)
    return {
        "ok": True,
        "manual_steps": list(gp.manual_steps),
        "steps_confirmed_by_provider_docs": gp.verified,
        "docs": gp.docs,
        "would_create": gp.creates,
        **_run_in_terminal(
            f"merqli golive {provider}", "Going live needs your confirmation and your live key."
        ),
    }

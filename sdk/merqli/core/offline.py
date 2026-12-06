"""Offline onboarding functions shared by the CLI and the MCP tools: init, simulate, listen.

No business logic lives in ``cli/`` or ``mcp/``; they call these. Nothing here returns a secret.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from merqli.envfile import setting
from merqli.init import InitOptions, InitPlan, apply_init, load_state, plan_init
from merqli.listen import is_listening
from merqli.simulate import SCENARIOS, Check, Sender, run_scenario
from merqli.testing import SIGNING_PROVIDERS, SigningProvider

__all__ = [
    "SCENARIOS",
    "Target",
    "init_apply",
    "init_plan",
    "listen_status",
    "resolve_target",
    "simulate",
]


def init_plan(root: Path, options: InitOptions | None = None) -> InitPlan:
    return plan_init(root, options)


def init_apply(root: Path, options: InitOptions | None = None) -> tuple[InitPlan, list[str]]:
    plan = plan_init(root, options)
    return plan, apply_init(root, plan)


class Target:
    """Where ``simulate`` sends, and how it signs. ``secret`` is never printed."""

    def __init__(self, url: str, scheme: SigningProvider, secret: str) -> None:
        self.url = url
        self.scheme = scheme
        self._secret = secret

    @property
    def secret(self) -> str:
        return self._secret

    def __repr__(self) -> str:
        return f"Target(url={self.url!r}, scheme={self.scheme!r}, secret=***)"


def resolve_target(
    root: Path, *, url: str | None = None, scheme: str | None = None, secret: str | None = None
) -> Target | None:
    """Fill the gaps from ``.merqli/state.json`` and ``.env``. ``None`` when no secret exists."""
    state = load_state(root)
    chosen = scheme or str(state.get("scheme", "dodo"))
    if chosen not in SIGNING_PROVIDERS:
        raise ValueError(f"scheme must be one of {', '.join(SIGNING_PROVIDERS)}")
    key = secret or setting("MERQLI_WEBHOOK_SECRET", root / ".env")
    if not key:
        return None
    target_url = url or "http://127.0.0.1:{port}{path}".format(
        port=state.get("port", 8000), path=state.get("webhook_path", "/billing/webhook")
    )
    return Target(target_url, chosen, key)


def simulate(
    target: Target, scenario: str, *, send: Sender | None = None
) -> dict[str, list[Check]]:
    """Run one scenario, or every one for ``"all"``. Keys are scenario names."""
    names = list(SCENARIOS) if scenario == "all" else [scenario]
    for name in names:
        if name not in SCENARIOS:
            raise KeyError(name)
    return {
        name: run_scenario(
            name, url=target.url, scheme=target.scheme, secret=target.secret, send=send
        )
        for name in names
    }


def listen_status(port: int) -> dict[str, Any]:
    return {"port": port, "listening": is_listening(port)}

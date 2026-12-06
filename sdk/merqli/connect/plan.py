"""``plan``: a pure function over the data file. The guide and the CLI both read this."""

from __future__ import annotations

from typing import Any

from merqli.connect.model import Mode, Step
from merqli.match.data import Provider

__all__ = ["plan", "verified_link"]


def verified_link(provider: Provider, *names: str) -> str | None:
    """First named link that is a real https URL. ``check`` never counts as a link."""
    links = provider.connect.links if provider.connect else {}
    for name in names:
        value = links.get(name)
        if isinstance(value, str) and value.startswith("https://"):
            return value
    return None


def docs_link(provider: Provider) -> str | None:
    if provider.connect and provider.connect.sources:
        return provider.connect.sources[0]
    return provider.site_source


def _permissions(provider: Provider) -> str:
    perms = provider.connect.key_permissions if provider.connect else {}
    scopes = perms.get("scopes")
    if isinstance(scopes, list | tuple):
        return ", ".join(str(s) for s in scopes if not str(s).endswith(":check"))
    return ", ".join(
        f"{k}: {v}" for k, v in perms.items() if k != "note" and isinstance(v, str) and v != "check"
    )


def plan(
    provider: Provider,
    mode: Mode,
    answers: dict[str, Any],
    state: dict[str, Any],
    *,
    has_ops: bool,
) -> list[Step]:
    """The steps to connect ``provider`` in ``mode``.

    A step is ``automated`` only when the data file says ``yes`` for it **and** an operations
    module is registered (``has_ops``); otherwise it is ``manual`` with exact instructions.
    """
    connect = provider.connect
    if connect is None:
        raise ValueError(f"{provider.id} has no connect data")
    caps = connect.capabilities
    saved: dict[str, Any] = state.get("objects", {}).get(provider.id, {}).get(mode, {})

    def auto(cap: str) -> bool:
        return has_ops and caps.get(cap) == "yes"

    key_link = (
        verified_link(provider, "keys_test", "keys", "dashboard_keys", "keys_help")
        if mode == "test"
        else verified_link(provider, "keys_live", "keys", "dashboard_keys", "keys_help")
    ) or docs_link(provider)
    steps = [
        Step(
            "key",
            "manual",
            "connect.step.key.title",
            needs=("key",),
            instructions_key="connect.step.key.manual"
            if has_ops
            else "connect.step.key.manual_local",
            link=key_link,
            est_minutes=3,
            params={"permissions": _permissions(provider) or "?"},
        ),
    ]
    if has_ops:
        steps.append(
            Step("verify_key", "automated", "connect.step.verify_key.title", needs=("key",))
        )
    steps.append(
        Step(
            "product",
            "automated" if auto("product_create") else "manual",
            "connect.step.product.title",
            instructions_key=None if auto("product_create") else "connect.step.product.manual",
            link=None if auto("product_create") else docs_link(provider),
            est_minutes=2,
            found="product_id" in saved,
        )
    )
    hook_auto = auto("webhook_create")
    steps.append(
        Step(
            "webhook",
            "automated" if hook_auto else "manual",
            "connect.step.webhook.title",
            needs=("public_url",),
            instructions_key=None if hook_auto else "connect.step.webhook.manual",
            link=None
            if hook_auto
            else (verified_link(provider, "dashboard") or docs_link(provider)),
            est_minutes=3,
            found="webhook_id" in saved,
        )
    )
    secret_auto = hook_auto and caps.get("webhook_secret") in ("on_create", "separate_call")
    steps.append(
        Step(
            "secret",
            "automated" if secret_auto else "manual",
            "connect.step.secret.title",
            needs=() if secret_auto else ("webhook_secret",),
            instructions_key=None if secret_auto else "connect.step.secret.manual",
            est_minutes=1,
        )
    )
    event_auto = auto("test_event_api")
    how = str(caps.get("test_event_other", "check"))
    steps.append(
        Step(
            "test_event",
            "automated" if event_auto else "manual",
            "connect.step.test_event.title",
            instructions_key=None if event_auto else "connect.step.test_event.manual",
            params={"how": how if how != "check" else "?"},
            est_minutes=1,
        )
    )
    steps.append(
        Step("verify_event", "automated", "connect.step.verify_event.title", needs=("public_url",))
    )
    return steps

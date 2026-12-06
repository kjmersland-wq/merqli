"""Which providers have an operations module. A dict, filled by ``providers/<name>/connect.py``."""

from __future__ import annotations

from collections.abc import Callable

import httpx

from merqli.connect.model import ConnectOps, Mode

OpsFactory = Callable[[str, Mode, httpx.Client | None], ConnectOps]
"""``(api_key, mode, client) -> ops``. ``client`` is injected in tests (MockTransport)."""

_REGISTRY: dict[str, OpsFactory] = {}


def register_ops(provider_id: str, factory: OpsFactory) -> None:
    _REGISTRY[provider_id] = factory


def unregister_ops(provider_id: str) -> None:
    _REGISTRY.pop(provider_id, None)


def ops_factory(provider_id: str) -> OpsFactory | None:
    return _REGISTRY.get(provider_id)


def has_ops(provider_id: str) -> bool:
    return provider_id in _REGISTRY

"""Per-provider, per-mode ids in ``.merqli/state.json``. No secrets, ever."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from merqli.connect.model import Mode
from merqli.init import STATE_PATH, load_state

__all__ = ["get_objects", "save_state", "set_objects"]


def get_objects(root: Path, provider_id: str, mode: Mode) -> dict[str, Any]:
    objects = load_state(root).get("objects", {})
    found = objects.get(provider_id, {}).get(mode, {}) if isinstance(objects, dict) else {}
    return dict(found) if isinstance(found, dict) else {}


def save_state(root: Path, state: dict[str, Any]) -> None:
    target = root / STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", "utf-8")


def set_objects(root: Path, provider_id: str, mode: Mode, **values: Any) -> None:
    state = load_state(root)
    objects = state.setdefault("objects", {})
    objects.setdefault(provider_id, {}).setdefault(mode, {}).update(values)
    save_state(root, state)

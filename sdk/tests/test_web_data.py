from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_web_providers_json_is_in_sync_with_the_yaml() -> None:
    spec = importlib.util.spec_from_file_location(
        "export_web_data", ROOT / "scripts" / "export_web_data.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.TARGET.read_text(encoding="utf-8") == module.render(), (
        "web/src/generated/providers.json is stale: run `python scripts/export_web_data.py`"
    )

"""Write the provider rules as JSON for the web app (web/src/generated/providers.json).

Python owns parsing and validation (YAML 1.1 quirks included), so the browser never parses YAML and
cannot disagree with the SDK. A test fails when the committed file is out of date.

    python scripts/export_web_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

from merqli.match import load_provider_data

TARGET = Path(__file__).resolve().parents[1] / "web" / "src" / "generated" / "providers.json"


def render() -> str:
    data = load_provider_data()
    payload = data.model_dump(mode="json")
    payload["verified_at"] = data.verified_at.isoformat()
    return json.dumps(payload, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(), encoding="utf-8")
    print(f"wrote {TARGET}")

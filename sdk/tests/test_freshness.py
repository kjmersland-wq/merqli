from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pytest

from merqli.match import load_provider_data
from merqli.match.freshness import STALE_AFTER_DAYS, days_since, is_stale, stale_providers

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((ROOT / "sdk/tests/golden/freshness_cases.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[f"{c['verified_at']}->{c['today']}" for c in CASES])
def test_freshness_table_shared_with_typescript(case: dict[str, object]) -> None:
    verified, today = (
        date.fromisoformat(str(case["verified_at"])),
        date.fromisoformat(str(case["today"])),
    )
    assert days_since(verified, today) == case["days"]
    assert is_stale(verified, today) is case["stale"]


def test_threshold_is_120_days() -> None:
    assert STALE_AFTER_DAYS == 120


def test_each_provider_uses_its_own_verified_at() -> None:
    data = load_provider_data()
    assert stale_providers(data, date(2026, 12, 6)) == []
    far = date(2027, 6, 1)
    assert {p.id for p in stale_providers(data, far)} == {p.id for p in data.providers}


def _script() -> object:
    spec = importlib.util.spec_from_file_location(
        "check_staleness", ROOT / "scripts/check_staleness.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_staleness"] = module
    spec.loader.exec_module(module)
    return module


def test_check_staleness_prints_warning_annotations_and_never_fails() -> None:
    script = _script()
    assert script.annotations(date(2026, 12, 6)) == []  # type: ignore[attr-defined]
    lines = script.annotations(date(2027, 6, 1))  # type: ignore[attr-defined]
    assert lines and all(line.startswith("::warning file=") for line in lines)
    assert any("Stale connect block" in line for line in lines)
    assert script.main([]) == 0  # type: ignore[attr-defined]

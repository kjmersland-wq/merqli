"""Print GitHub ``::warning::`` annotations for providers whose rules are older than 120 days.

Never fails the build: a stale rule is a reminder to re-check the provider, not a broken test.

    python scripts/check_staleness.py [--today YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
from datetime import date

from merqli.match import load_provider_data
from merqli.match.freshness import STALE_AFTER_DAYS, days_since, stale_providers

FILE = "sdk/merqli/match/data/providers.yaml"


def annotations(today: date | None = None) -> list[str]:
    out: list[str] = []
    for provider in stale_providers(load_provider_data(), today):
        age = days_since(provider.verified_at, today)
        base = f"{provider.name} rules were last verified {provider.verified_at} ({age} days ago"
        out.append(
            f"::warning file={FILE},title=Stale provider rules::{base}, limit {STALE_AFTER_DAYS})."
        )
        if provider.connect is not None:
            out.append(
                f"::warning file={FILE},title=Stale connect block::{provider.name} connect data "
                f"depends on the same {provider.verified_at} check ({age} days ago)."
            )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", type=date.fromisoformat, default=None)
    args = parser.parse_args(argv)
    lines = annotations(args.today)
    print("\n".join(lines) if lines else "All provider rules are fresh.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

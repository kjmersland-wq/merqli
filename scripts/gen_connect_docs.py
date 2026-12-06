"""Generate the per-provider automation table in docs/CONNECT.md from providers.yaml.

``python scripts/gen_connect_docs.py`` rewrites the block between the markers; ``--check`` exits 1
when the file is stale (a test runs it).
"""

from __future__ import annotations

import sys
from pathlib import Path

from merqli.match.data import load_provider_data

DOC = Path(__file__).resolve().parent.parent / "docs" / "CONNECT.md"
BEGIN, END = "<!-- BEGIN GENERATED: automation table -->", "<!-- END GENERATED -->"
COLUMNS = (
    ("webhook_create", "Webhook"),
    ("webhook_secret", "Secret"),
    ("product_create", "Product"),
    ("price_create", "Price"),
    ("checkout_create", "Checkout"),
    ("test_event_api", "Test event API"),
)


def table() -> str:
    head = (
        "| Provider | "
        + " | ".join(label for _, label in COLUMNS)
        + " | Third-party OAuth | Go-live steps confirmed |"
    )
    rule = "|" + "---|" * (len(COLUMNS) + 3)
    rows = [head, rule]
    for provider in load_provider_data().providers:
        c = provider.connect
        if c is None:
            continue
        cells = [f"`{c.capabilities.get(key, 'check')}`" for key, _ in COLUMNS]
        oauth = c.capabilities.get("oauth_third_party", "check")
        rows.append(
            f"| {provider.name} | " + " | ".join(cells) + f" | `{oauth}` | `{c.golive_verified}` |"
        )
    return "\n".join(rows)


def render(current: str) -> str:
    start, stop = current.index(BEGIN) + len(BEGIN), current.index(END)
    return current[:start] + "\n\n" + table() + "\n\n" + current[stop:]


def main(argv: list[str]) -> int:
    current = DOC.read_text("utf-8")
    new = render(current)
    if "--check" in argv:
        return 0 if new == current else 1
    DOC.write_text(new, "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

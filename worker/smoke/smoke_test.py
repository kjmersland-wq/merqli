"""Black-box smoke test against a running Worker (``pywrangler dev``, default :8787).

    uv run --with httpx --with-editable ../.. python smoke_test.py [base_url]

Reads the same secrets as ``.dev.vars`` so it can sign events with ``merqli.testing``. Prints
timings; exits non-zero on any failed check.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import httpx

from merqli.testing import sign_webhook


def load_vars() -> dict[str, str]:
    path = Path(__file__).with_name(".dev.vars")
    out: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            out[key.strip()] = value.strip()
    return out


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8787"
    env = load_vars()
    payload = {"id": "evt_smoke", "event_id": "evt_smoke", "type": "smoke"}
    failures = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        failures += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  {name} {detail}")

    t0 = time.perf_counter()
    first = httpx.get(f"{base}/health", timeout=120)
    print(
        f"first request (cold): {time.perf_counter() - t0:.2f}s -> {first.status_code} {first.text}"
    )
    t0 = time.perf_counter()
    httpx.get(f"{base}/health", timeout=30)
    print(f"second request (warm): {(time.perf_counter() - t0) * 1000:.0f}ms")

    cases = [
        ("stripe", "stripe", "STRIPE_WEBHOOK_SECRET", ""),
        ("standard", "dodo", "STANDARD_WEBHOOK_SECRET", ""),
        ("standard", "polar", "STANDARD_WEBHOOK_SECRET", "?provider=polar"),
        ("paddle", "paddle", "PADDLE_WEBHOOK_SECRET", ""),
        ("freemius", "freemius", "FREEMIUS_SECRET", ""),
    ]
    for scheme, signer, name, query in cases:
        signed = sign_webhook(signer, payload, env[name])  # type: ignore[arg-type]
        url = f"{base}/webhooks/{scheme}{query}"
        t0 = time.perf_counter()
        ok = httpx.post(url, content=signed.body, headers=signed.headers, timeout=30)
        ms = (time.perf_counter() - t0) * 1000
        check(f"{signer} valid", ok.status_code == 200, f"{ms:.0f}ms {ok.text}")
        bad = httpx.post(url, content=signed.body + b" ", headers=signed.headers, timeout=30)
        check(f"{signer} tampered -> 401", bad.status_code == 401)
        if signer != "freemius":  # Freemius has no timestamp
            old = sign_webhook(signer, payload, env[name], timestamp=1_000_000_000)  # type: ignore[arg-type]
            r = httpx.post(url, content=old.body, headers=old.headers, timeout=30)
            check(f"{signer} expired -> 401", r.status_code == 401)

    selftest = httpx.get(f"{base}/selftest", timeout=30)
    check("selftest (merqli.testing inside the Worker)", selftest.status_code == 200, selftest.text)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

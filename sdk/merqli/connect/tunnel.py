"""A local tunnel for the webhook URL. Documented, not bundled: Merqli never installs anything.

``cloudflared`` quick tunnels give a random ``https://....trycloudflare.com`` URL that changes on
every restart. ``merqli doctor`` notices a stale URL and ``merqli connect --update-url`` fixes it.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time

TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
ONE_LINER = "cloudflared tunnel --url http://localhost:{port}"
DOCS = "https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/"


def find_cloudflared() -> str | None:
    return shutil.which("cloudflared")


def parse_tunnel_url(line: str) -> str | None:
    found = TUNNEL_URL.search(line)
    return found.group(0) if found else None


def start_tunnel(port: int, *, timeout: float = 30.0) -> tuple[subprocess.Popen[str], str] | None:
    """Run cloudflared and wait for its URL. The caller stops the process. ``None`` if no URL."""
    binary = find_cloudflared()
    if binary is None:
        return None
    proc = subprocess.Popen(
        [binary, "tunnel", "--url", f"http://localhost:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    found: list[str] = []

    def read() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            url = parse_tunnel_url(line)
            if url:
                found.append(url)
                return

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and not found and proc.poll() is None:
        time.sleep(0.2)
    if not found:
        proc.terminate()
        return None
    return proc, found[0]

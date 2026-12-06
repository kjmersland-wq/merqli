"""Read and write ``.env`` files without a dependency. Values are never logged."""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["read_env", "setting", "write_env_value"]


def read_env(path: str | Path = ".env") -> dict[str, str]:
    """Parse ``KEY=value`` lines. Ignores comments and blanks; strips one pair of quotes."""
    file = Path(path)
    if not file.exists():
        return {}
    out: dict[str, str] = {}
    for line in file.read_text("utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, _, value = text.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def setting(name: str, path: str | Path = ".env", default: str | None = None) -> str | None:
    """Environment variable first, then the ``.env`` file."""
    return os.environ.get(name) or read_env(path).get(name) or default


def write_env_value(path: str | Path, key: str, value: str) -> None:
    """Set ``key`` in the file (keeps other lines), creating it with mode 0600."""
    file = Path(path)
    lines = file.read_text("utf-8").splitlines() if file.exists() else []
    new = f"{key}={value}"
    for i, line in enumerate(lines):
        if line.strip().startswith(f"{key}="):
            lines[i] = new
            break
    else:
        lines.append(new)
    file.write_text("\n".join(lines) + "\n", "utf-8")
    file.chmod(0o600)

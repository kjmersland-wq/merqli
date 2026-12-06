"""Key handling. A key is never a CLI argument, never printed, never logged.

Sources, in order: the environment or ``.env`` (set by you earlier), standard input, a hidden
prompt. Stored in ``.env`` (mode 0600, gitignored) or, with the optional ``keyring`` extra, the OS
keyring. Test and live keys use separate names and are never copied between modes.
"""

from __future__ import annotations

import getpass
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from merqli.connect.model import Mode
from merqli.envfile import read_env, setting, write_env_value
from merqli.match.data import Provider

__all__ = ["KeyRefused", "acquire", "check_key_mode", "env_name", "mask", "store_value"]

Store = Literal["env", "keyring"]
Kind = Literal["API_KEY", "WEBHOOK_SECRET"]


class KeyRefused(ValueError):
    """The key was refused. ``message_key`` is a catalog key; the key is never in it."""

    def __init__(self, message_key: str) -> None:
        super().__init__(message_key)
        self.message_key = message_key


def env_name(provider_id: str, mode: Mode, kind: Kind = "API_KEY") -> str:
    infix = "" if mode == "test" else "LIVE_"
    return f"{provider_id.upper()}_{infix}{kind}"


def mask(value: str) -> str:
    """Prefix and last four characters only, e.g. ``dodo_test_...a1b2``."""
    if len(value) <= 12:
        return "****"
    head = value[: value.find("_", value.find("_") + 1) + 1] if "_" in value[:12] else value[:4]
    return f"{head}...{value[-4:]}"


def _prefixes(text: object) -> list[str]:
    if not isinstance(text, str) or text.strip() in ("", "check"):
        return []
    return [part.strip() for part in text.split(" or ") if part.strip()]


def check_key_mode(
    provider: Provider, key: str, mode: Mode, *, allow_unrestricted: bool = False
) -> str | None:
    """Raise :class:`KeyRefused` for a key that does not belong in ``mode``.

    Returns a message key to show as a note when the data file cannot tell the mode from the key
    (no prefix, or prefix ``check``): then the mode comes from the environment you configured.
    """
    connect = provider.connect
    if connect is None:
        raise KeyRefused("connect.refuse.no_connect")
    test = _prefixes(connect.test_env.get("test_key_prefix"))
    live = _prefixes(connect.test_env.get("live_key_prefix"))
    is_live = any(key.startswith(p) for p in live)
    is_test = any(key.startswith(p) for p in test)
    if mode == "test" and is_live:
        raise KeyRefused("connect.refuse.live_key")
    if mode == "live" and is_test:
        raise KeyRefused("connect.refuse.test_key_in_live")
    unrestricted = connect.key_permissions.get("unrestricted_key_prefixes") or []
    if any(key.startswith(p) for p in unrestricted) and not allow_unrestricted:
        raise KeyRefused("connect.refuse.unrestricted")
    if mode == "test" and not is_test:
        return "connect.note.mode_from_environment"
    if mode == "live" and live and not is_live:
        raise KeyRefused("connect.refuse.not_a_live_key")
    if mode == "live" and not live:
        return "connect.note.mode_from_environment"
    return None


def acquire(
    root: Path,
    provider_id: str,
    mode: Mode,
    *,
    use_stdin: bool = False,
    prompt: Callable[[str], str] = getpass.getpass,
    interactive: bool | None = None,
) -> tuple[str | None, str]:
    """``(key, source)``; source is ``env``, ``stdin`` or ``prompt``. ``None`` when unavailable."""
    name = env_name(provider_id, mode)
    existing = setting(name, root / ".env")
    if existing:
        return existing, "env"
    if use_stdin:
        text = sys.stdin.read().strip()
        return (text or None), "stdin"
    tty = sys.stdin.isatty() if interactive is None else interactive
    if tty:
        text = prompt(f"{name}: ").strip()
        return (text or None), "prompt"
    return None, "none"


def store_value(root: Path, name: str, value: str, store: Store = "env") -> str:
    """Save a secret. Returns where it went (never the value)."""
    if store == "keyring":
        try:
            import keyring  # type: ignore[import-not-found,unused-ignore]
        except ImportError as exc:
            raise KeyRefused("connect.refuse.no_keyring") from exc
        keyring.set_password("merqli", name, value)
        return "keyring"
    write_env_value(root / ".env", name, value)
    return ".env"


def stored(root: Path, name: str) -> bool:
    return bool(setting(name, root / ".env")) or bool(read_env(root / ".env").get(name))

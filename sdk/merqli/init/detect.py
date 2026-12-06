"""Find out what kind of Python project this is. Reads files only: no network, no imports."""

from __future__ import annotations

import re
from pathlib import Path

FRAMEWORKS = ("django", "fastapi", "flask")  # priority order when several are found
_SKIP = {".venv", "venv", "node_modules", ".git", "site-packages", "__pycache__", "build", "dist"}
_DEPFILES = ("pyproject.toml", "Pipfile", "setup.cfg", "setup.py")
_NAME = re.compile(r"(?<![\w-])(django|fastapi|flask)(?![\w-])", re.IGNORECASE)
_IMPORT = re.compile(r"^\s*(?:from|import)\s+(django|fastapi|flask)\b", re.MULTILINE)


def _dependency_files(root: Path) -> list[Path]:
    files = [root / name for name in _DEPFILES]
    files += sorted(root.glob("requirements*.txt"))
    return [f for f in files if f.is_file()]


def _python_files(root: Path) -> list[Path]:
    found = list(root.glob("*.py"))
    for child in sorted(root.iterdir()):
        if child.is_dir() and child.name not in _SKIP and not child.name.startswith("."):
            found += list(child.glob("*.py"))
    return found[:200]


def detect_frameworks(root: Path) -> list[str]:
    """Frameworks found in the project, most likely first (empty: plain ASGI/WSGI)."""
    seen: set[str] = set()
    if (root / "manage.py").is_file():
        seen.add("django")
    for file in _dependency_files(root):
        seen.update(m.lower() for m in _NAME.findall(file.read_text("utf-8", errors="ignore")))
    for file in _python_files(root):
        seen.update(_IMPORT.findall(file.read_text("utf-8", errors="ignore")))
    return [name for name in FRAMEWORKS if name in seen]


def detect_package_manager(root: Path) -> str:
    """``uv``, ``poetry`` or ``pip``. Only used to print the right install hint."""
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text("utf-8", errors="ignore") if pyproject.is_file() else ""
    if (root / "uv.lock").is_file() or "[tool.uv" in text:
        return "uv"
    if (root / "poetry.lock").is_file() or "[tool.poetry" in text:
        return "poetry"
    return "pip"


INSTALL_HINT = {"uv": "uv add merqli", "poetry": "poetry add merqli", "pip": "pip install merqli"}

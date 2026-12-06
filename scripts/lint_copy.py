"""Copy lint: banned phrases, style limits and key parity of en against no, pl, sv and de.

    python scripts/lint_copy.py            # lint the files listed in scripts/copy_rules.yaml
    python scripts/lint_copy.py FILE...    # file pairs: en.json no.json [en2.json pl.json ...]

The language of the second file of a pair comes from its name (``pl.json``, ``messages.de.json``).

Prints ``file:key: reason`` for each violation and exits 1 if there is any.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
RULES_FILE = ROOT / "scripts" / "copy_rules.yaml"

EMOJI = re.compile("[\U0001f300-\U0001faff☀-➿⭐⭕️]")
CAPS = re.compile(r"(?<![\w{])[A-ZÆØÅ]{2,}(?![\w}])")
PLACEHOLDER = re.compile(r"\{\w+\}")


def load_rules(path: Path = RULES_FILE) -> dict[str, Any]:
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(rules, dict)
    return rules


def _phrase_regex(phrase: str) -> re.Pattern[str]:
    parts = [re.escape(p.strip()) for p in phrase.split("...")]
    body = r".{1,40}?".join(parts)
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def compile_banned(rules: dict[str, Any]) -> dict[str, list[tuple[str, re.Pattern[str]]]]:
    return {
        lang: [(p, _phrase_regex(p)) for p in phrases] for lang, phrases in rules["banned"].items()
    }


def _is_strict(key: str, rules: dict[str, Any]) -> bool:
    return any(re.search(p, key) for p in rules["style"]["strict_key_patterns"])


def lint_value(
    key: str,
    text: str,
    lang: str,
    rules: dict[str, Any],
    banned: dict[str, list[tuple[str, re.Pattern[str]]]],
) -> list[str]:
    problems: list[str] = []
    for phrase, pattern in banned.get(lang, []):
        if pattern.search(text):
            problems.append(f"banned phrase '{phrase}'")
    if EMOJI.search(text):
        problems.append("emoji in UI copy")
    style = rules["style"]
    strict = _is_strict(key, rules)
    exclaims = text.count("!")
    if exclaims > (0 if strict else style["max_exclamations"]):
        problems.append(
            "too many exclamation marks" if not strict else "exclamation mark in heading or error"
        )
    dashes = text.count("—")
    if dashes > (0 if strict else style["max_em_dashes"]):
        problems.append("too many em dashes" if not strict else "em dash in heading or error")
    allowed = set(style["caps_allowlist"]) | set(rules.get("quoted_ui_names") or [])
    scrubbed = PLACEHOLDER.sub("", text)
    for word in CAPS.findall(scrubbed):
        if word not in allowed:
            problems.append(f"ALL CAPS word '{word}'")
    return problems


def _identical_ok(key: str, value: str, rules: dict[str, Any]) -> bool:
    ident = rules["identical"]
    if value in ident["allow_values"]:
        return True
    if any(re.search(p, key) for p in ident["allow_key_patterns"]):
        return True
    # Pure placeholders, numbers and code-like strings carry no language.
    return not re.search(r"[A-Za-zÆØÅæøå]{3,}", PLACEHOLDER.sub("", value))


def lang_of(path: Path) -> str:
    """``locales/pl.json`` and ``messages.pl.json`` give ``pl``; ``nb`` is an alias of ``no``."""
    code = path.stem.split(".")[-1].lower()
    return "no" if code == "nb" else code


def lint_pair(
    en: dict[str, str],
    other: dict[str, str],
    rules: dict[str, Any],
    names: tuple[str, str],
    lang: str = "no",
) -> list[str]:
    banned = compile_banned(rules)
    out: list[str] = []
    for key in sorted(set(en) - set(other)):
        out.append(f"{names[1]}:{key}: missing in {lang}")
    for key in sorted(set(other) - set(en)):
        out.append(f"{names[0]}:{key}: missing in en")
    for code, data, name in (("en", en, names[0]), (lang, other, names[1])):
        for key, value in data.items():
            for problem in lint_value(key, str(value), code, rules, banned):
                out.append(f"{name}:{key}: {problem}")
    for key in sorted(set(en) & set(other)):
        if en[key] == other[key] and not _identical_ok(key, en[key], rules):
            out.append(f"{names[1]}:{key}: {lang} text is identical to en (write it natively)")
    return out


def _load(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {str(k): str(v) for k, v in data.items()}


def run(pairs: Iterable[tuple[Path, Path]], rules: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for en_path, other_path in pairs:
        problems += lint_pair(
            _load(en_path),
            _load(other_path),
            rules,
            (en_path.name, other_path.name),
            lang_of(other_path),
        )
    return problems


def main(argv: list[str]) -> int:
    rules = load_rules()
    if argv:
        if len(argv) % 2:
            print("usage: lint_copy.py [EN.json OTHER.json]...", file=sys.stderr)
            return 2
        pairs = [(Path(a), Path(b)) for a, b in zip(argv[::2], argv[1::2], strict=True)]
    else:
        pairs = [(ROOT / a, ROOT / b) for a, b in rules["scan"]]
    problems = run(pairs, rules)
    for line in problems:
        print(line)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

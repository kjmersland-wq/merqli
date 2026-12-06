"""``merqli init``: plan and write a working billing module into the user's project.

``plan_init`` is pure over the project directory (it reads, never writes); ``apply_init`` writes.
Re-running changes nothing. Files you edited are kept unless ``force`` is set. ``.env`` is never
overwritten: init only adds the two local test lines when they are missing.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from merqli.envfile import read_env, write_env_value
from merqli.init.detect import (
    FRAMEWORKS,
    INSTALL_HINT,
    detect_frameworks,
    detect_package_manager,
)
from merqli.match.data import load_provider_data
from merqli.testing import generate_webhook_secret

__all__ = [
    "FRAMEWORKS",
    "InitOptions",
    "InitPlan",
    "PlannedFile",
    "apply_init",
    "detect_frameworks",
    "load_state",
    "plan_init",
]

Action = Literal["create", "unchanged", "overwrite", "keep", "update"]
WEBHOOK_PATH = "/billing/webhook"
PORTS = {"fastapi": 8000, "flask": 5000, "django": 8000, "asgi": 8000}
DISCLAIMER = (
    "This is information, not legal, tax, or accounting advice. Confirm figures and your "
    "situation with a qualified adviser (in Poland: a księgowa). Values can become out of date."
)
GITIGNORE_LINES = (".env", "merqli_billing.db")
STATE_PATH = ".merqli/state.json"
ANSWERS_PATH = ".merqli/answers.json"


@dataclass(frozen=True)
class InitOptions:
    framework: str | None = None  # None: detect
    seller_of_record: Literal["provider", "merchant"] = "provider"
    billing: Literal["one_time", "subscription", "both"] = "both"
    licenses: bool = False
    provider: str = "testing"
    force: bool = False
    project_id: str | None = None


@dataclass(frozen=True)
class PlannedFile:
    path: str
    content: str
    action: Action


@dataclass(frozen=True)
class InitPlan:
    framework: str
    detected: list[str]
    package_manager: str
    files: list[PlannedFile]
    env_additions: list[str]
    notes: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        """Plain data for the MCP tool and ``--dry-run --json``. No file contents, no secrets."""
        out = asdict(self)
        out["files"] = [{"path": f.path, "action": f.action} for f in self.files]
        return out


def _template(framework: str, name: str) -> str:
    return (resources.files("merqli") / "init" / "templates" / framework / name).read_text("utf-8")


def _template_files(framework: str) -> list[tuple[str, str]]:
    base = resources.files("merqli") / "init" / "templates"
    out: list[tuple[str, str]] = []
    for group in ("common", framework):
        folder = base / group
        if not folder.is_dir():
            continue
        for item in sorted(folder.iterdir(), key=lambda p: p.name):
            if item.is_dir():
                for sub in sorted(item.iterdir(), key=lambda p: p.name):
                    out.append(
                        (f"{item.name}/{sub.name.removesuffix('.tmpl')}", sub.read_text("utf-8"))
                    )
    return out


def _fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def _env_example() -> str:
    lines = [
        "# Copy to .env and fill in. Never commit .env.",
        "# MERQLI_PROVIDER=testing needs no account: `merqli simulate` sends signed fake events.",
        "MERQLI_PROVIDER=testing",
        "MERQLI_WEBHOOK_SECRET=",
        "",
        "# Real providers. The names are Merqli's convention; `merqli connect` fills them in.",
    ]
    for provider in load_provider_data().providers:
        prefix = provider.id.upper()
        lines += ["", f"# {provider.name}", f"{prefix}_API_KEY=", f"{prefix}_WEBHOOK_SECRET="]
    return "\n".join(lines) + "\n"


def _compliance(o: InitOptions) -> str:
    if o.seller_of_record == "provider":
        who = (
            "Your provider is the **Merchant of Record**: it sells to the customer, collects and "
            "remits sales tax and VAT, and pays you out. You still owe income tax on what you "
            "receive, and the provider's terms apply to what you may sell."
        )
        todo = [
            "Check that your product and country are accepted (`merqli check`).",
            "Keep your own records of payouts for your income tax.",
            "Show the provider's name as seller where its terms ask for it.",
        ]
    else:
        who = (
            "You are the **seller**; the provider is only the payment processor. You owe VAT or "
            "sales tax yourself (in the EU, possibly through OSS) and you issue the invoices."
        )
        todo = [
            "Register for VAT or sales tax where required, and decide how you collect it.",
            "Issue compliant invoices and keep them.",
            "Ask a qualified adviser about cross-border sales before you go live.",
        ]
    items = "\n".join(f"- [ ] {t}" for t in todo)
    return (
        f"# Compliance notes\n\n> {DISCLAIMER}\n\n{who}\n\n## Before you take real payments\n\n"
        f"{items}\n\nGenerated by `merqli init`. Edit freely.\n"
    )


def _state(root: Path, framework: str, o: InitOptions) -> str:
    existing = load_state(root)
    fresh: dict[str, Any] = {
        "version": 1,
        "project_id": o.project_id or uuid.uuid4().hex[:12],
        "provider": o.provider,
        "mode": "test",
        "framework": framework,
        "webhook_path": WEBHOOK_PATH,
        "port": PORTS[framework],
        "scheme": "dodo",
        "objects": {},
    }
    merged = {**fresh, **existing}
    return json.dumps(merged, indent=2, sort_keys=True) + "\n"


def load_state(root: Path) -> dict[str, Any]:
    file = root / STATE_PATH
    if not file.is_file():
        return {}
    try:
        data = json.loads(file.read_text("utf-8"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def load_answers(root: Path) -> dict[str, Any]:
    file = root / ANSWERS_PATH
    try:
        data = json.loads(file.read_text("utf-8")) if file.is_file() else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def _decide(root: Path, rel: str, content: str, force: bool) -> Action:
    target = root / rel
    if not target.exists():
        return "create"
    if target.read_text("utf-8") == content:
        return "unchanged"
    return "overwrite" if force else "keep"


def _gitignore(root: Path) -> PlannedFile:
    target = root / ".gitignore"
    current = target.read_text("utf-8") if target.is_file() else ""
    have = {line.strip() for line in current.splitlines()}
    missing = [line for line in GITIGNORE_LINES if line not in have]
    if not missing:
        return PlannedFile(".gitignore", current, "unchanged")
    sep = "" if current == "" or current.endswith("\n") else "\n"
    return PlannedFile(
        ".gitignore", current + sep + "\n".join(missing) + "\n", "update" if current else "create"
    )


def plan_init(root: Path, options: InitOptions | None = None) -> InitPlan:
    """What ``init`` would do in ``root``. Reads only."""
    o = options or InitOptions()
    detected = detect_frameworks(root)
    framework = o.framework or (detected[0] if detected else "asgi")
    if framework not in (*FRAMEWORKS, "asgi"):
        raise ValueError(f"unknown framework {framework!r}")
    values = {
        "BILLING": o.billing,
        "SOR": o.seller_of_record,
        "WEBHOOK_PATH": WEBHOOK_PATH,
    }
    files = [
        PlannedFile(rel, content, _decide(root, rel, content, o.force))
        for rel, raw in _template_files(framework)
        for content in [_fill(raw, values)]
    ]
    for rel, content in (
        (".env.example", _env_example()),
        ("COMPLIANCE.md", _compliance(o)),
        (STATE_PATH, _state(root, framework, o)),
        (
            ANSWERS_PATH,
            json.dumps(
                {
                    **load_answers(root),
                    "seller_of_record": o.seller_of_record,
                    "billing": o.billing,
                    "licenses": o.licenses,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
        ),
    ):
        action = _decide(root, rel, content, o.force)
        if rel == ANSWERS_PATH and action == "keep":
            action = "update"  # your latest answers always win; this file is data, not code
        files.append(PlannedFile(rel, content, action))
    files.append(_gitignore(root))

    env = read_env(root / ".env")
    additions = [k for k in ("MERQLI_PROVIDER", "MERQLI_WEBHOOK_SECRET") if not env.get(k)]
    pm = detect_package_manager(root)
    notes = []
    if not detected and not o.framework:
        notes.append(
            "No FastAPI, Flask or Django found. Generated the framework-free core "
            "(billing/webhook.py): call handle_webhook(raw_body, headers) from your own route."
        )
    return InitPlan(
        framework=framework,
        detected=detected,
        package_manager=pm,
        files=files,
        env_additions=additions,
        notes=notes,
        next_steps=_next_steps(framework, pm),
    )


def _next_steps(framework: str, pm: str) -> list[str]:
    mount = {
        "fastapi": "from billing.routes import router; app.include_router(router)",
        "flask": "from billing.routes import billing_bp; app.register_blueprint(billing_bp)",
        "django": 'path("", include("billing.urls")) in your project urls.py',
        "asgi": "call billing.webhook.handle_webhook(raw_body, headers) from your own route",
    }[framework]
    return [
        f"Install: {INSTALL_HINT[pm]}",
        f"Mount it: {mount}",
        "Run your app, then: merqli simulate",
    ]


def apply_init(root: Path, plan: InitPlan) -> list[str]:
    """Write the plan. Returns the paths that changed."""
    changed: list[str] = []
    for item in plan.files:
        if item.action in ("create", "overwrite", "update"):
            target = root / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.content, "utf-8")
            changed.append(item.path)
    env_file = root / ".env"
    scheme = str(load_state(root).get("scheme", "dodo"))
    for key in plan.env_additions:
        if key == "MERQLI_PROVIDER":
            write_env_value(env_file, key, str(load_state(root).get("provider", "testing")))
        else:
            secret = generate_webhook_secret(scheme)  # type: ignore[arg-type]
            write_env_value(env_file, key, secret)
        changed.append(f".env ({key})")
    return changed

"""Who should handle VAT and sales tax: a Merchant of Record (``mor``) or you (``self``).

Deterministic and data-driven. The first rule is forced by the provider data; after that at most
five named scored rules vote. There is no provider-specific branch here: providers only
count as "available" through their ``role`` and their eligibility status.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from merqli.match.data import PRODUCT_CATEGORIES, ProviderData
from merqli.match.types import (
    Answers,
    FeeBreakdown,
    Reason,
    TaxAdvice,
    TaxExample,
)
from merqli.money import Money

Model = Literal["mor", "self"]
Role = Literal["merchant_of_record", "processor"]

ROLE_FOR: dict[Model, Role] = {"mor": "merchant_of_record", "self": "processor"}

# Fit points the advised model's providers get when the buyer answered "unsure".
TAX_ADVICE_BONUS = 6
# A score gap at or above these values is "high" / "medium" confidence; anything lower is "low".
HIGH_CONFIDENCE_GAP = 4
MEDIUM_CONFIDENCE_GAP = 2
# Stand-ins for the "monthly sales" buckets, used only to illustrate a yearly fee gap.
SALES_PER_MONTH = {"under_20": 10, "20_to_200": 100, "over_200": 400}

_DIGITAL_AND_SERVICES = tuple(c for c in PRODUCT_CATEGORIES if c not in ("physical_goods",))


@dataclass(frozen=True)
class Rule:
    id: str
    leans: Model
    points: Callable[[Answers], int]
    source_key: str | None = None


def _solo(a: Answers) -> int:
    return 2 if a.entity in ("individual", "sole_trader") else 0


def _consumers_in_regions(a: Answers) -> int:
    sells_digital = any(s in _DIGITAL_AND_SERVICES for s in a.sells)
    return 2 if sells_digital and a.buyers in ("eu", "worldwide") else 0


def _low_volume(a: Answers) -> int:
    return {"under_20": 2, "20_to_200": 1}.get(a.monthly_sales or "", 0)


def _high_volume_company(a: Answers) -> int:
    return 3 if a.monthly_sales == "over_200" and a.entity == "company" else 0


def _subscriptions_in_regions(a: Answers) -> int:
    return 1 if a.billing == "subscription" and a.buyers != "mostly_home_country" else 0


RULES: tuple[Rule, ...] = (
    Rule("solo_entity", "mor", _solo),
    Rule("consumers_regions", "mor", _consumers_in_regions, "eu_oss"),
    Rule("low_volume", "mor", _low_volume),
    Rule("high_volume_company", "self", _high_volume_company),
    Rule("subscriptions_regions", "mor", _subscriptions_in_regions),
)


def _other(model: Model) -> Model:
    return "self" if model == "mor" else "mor"


def advise_model(
    answers: Answers, available: dict[Role, bool], data: ProviderData
) -> tuple[Model, Literal["high", "medium", "low"], tuple[Reason, ...]]:
    """Pick a model. ``available[role]`` is whether any provider of that role is eligible or
    ``check`` for these answers."""
    has_mor = available["merchant_of_record"]
    has_processor = available["processor"]
    if has_mor != has_processor:  # data-forced: only one model is open to these answers
        forced: Model = "mor" if has_mor else "self"
        return (
            forced,
            "high",
            (
                Reason(
                    code="tax_forced",
                    message_key=f"match.tax.forced_{forced}",
                    params={"model": f"t:match.tax.model.{forced}"},
                ),
            ),
        )

    score = {"mor": 0, "self": 0}
    fired: list[tuple[Rule, int]] = []
    for rule in RULES:
        pts = rule.points(answers)
        if pts:
            score[rule.leans] += pts
            fired.append((rule, pts))
    gap = abs(score["mor"] - score["self"])
    # Ties go to a Merchant of Record: the simpler start.
    winner: Model = "self" if score["self"] > score["mor"] else "mor"
    confidence: Literal["high", "medium", "low"] = (
        "high"
        if gap >= HIGH_CONFIDENCE_GAP
        else "medium"
        if gap >= MEDIUM_CONFIDENCE_GAP
        else "low"
    )

    def reason(rule: Rule, pts: int) -> Reason:
        fact = data.tax_context.get(rule.source_key) if rule.source_key else None
        return Reason(
            code=f"tax_rule_{rule.id}",
            message_key=f"match.tax.rule.{rule.id}",
            params={"model": f"t:match.tax.model.{rule.leans}"},
            points=pts,
            source_url=fact.source if fact else None,
        )

    supporting = sorted((f for f in fired if f[0].leans == winner), key=lambda f: -f[1])
    opposing = sorted((f for f in fired if f[0].leans != winner), key=lambda f: -f[1])
    reasons = [reason(r, p) for r, p in supporting] + [reason(r, p) for r, p in opposing]
    if score["mor"] == score["self"]:
        reasons.append(Reason(code="tax_tie", message_key="match.tax.tie"))
    return winner, confidence, tuple(reasons)


@dataclass(frozen=True)
class Candidate:
    provider_id: str
    role: Role
    status: str  # "eligible" | "needs_check" | "not_eligible"
    fee: FeeBreakdown


def _pick(candidates: Iterable[Candidate], role: Role) -> Candidate | None:
    pool = [c for c in candidates if c.role == role and c.status != "not_eligible"]
    if not pool:
        return None
    return min(
        pool,
        key=lambda c: (
            c.status != "eligible",
            c.fee.approximate,
            c.fee.provider_fee.amount,
            c.provider_id,
        ),
    )


def build_example(answers: Answers, candidates: Sequence[Candidate]) -> TaxExample | None:
    """Cheapest MoR vs cheapest processor for one sale; a yearly gap only when it is honest."""
    mor = _pick(candidates, "merchant_of_record")
    proc = _pick(candidates, "processor")
    if mor is None or proc is None:
        return None
    approximate = mor.fee.approximate or proc.fee.approximate
    per_month = SALES_PER_MONTH.get(answers.monthly_sales or "")
    gap: Money | None = None
    direction: Literal["mor_costs_more", "mor_costs_less"] | None = None
    if per_month is not None and not approximate:
        diff = mor.fee.provider_fee.amount - proc.fee.provider_fee.amount
        gap = Money(amount=abs(diff) * per_month * 12, currency=answers.currency)
        direction = "mor_costs_more" if diff >= 0 else "mor_costs_less"
    return TaxExample(
        mor_provider_id=mor.provider_id,
        mor_fee=mor.fee,
        processor_provider_id=proc.provider_id,
        processor_fee=proc.fee,
        sales_per_month=per_month,
        yearly_gap=gap,
        gap_direction=direction,
        approximate=approximate,
    )


def make_advice(
    answers: Answers,
    available: dict[Role, bool],
    candidates: Sequence[Candidate],
    data: ProviderData,
) -> TaxAdvice:
    model, confidence, reasons = advise_model(answers, available, data)
    return TaxAdvice(
        recommended=model,
        confidence=confidence,
        reasons=reasons,
        example=build_example(answers, candidates),
    )

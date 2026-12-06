"""Deterministic matching. All provider facts come from the data file; there is no provider-specific
branch anywhere in this module."""

from __future__ import annotations

from dataclasses import dataclass, field

from merqli.match.data import Provider, ProviderData, Tri, load_provider_data
from merqli.match.fees import compute_fee
from merqli.match.tax import ROLE_FOR, TAX_ADVICE_BONUS, Candidate, make_advice
from merqli.match.types import (
    Answers,
    ExcludedProvider,
    FeeBreakdown,
    ProviderMatch,
    Reason,
    Recommendation,
    Section,
    Status,
)

# Fit score, 0-100. Base 50; every adjustment below produces a Reason carrying its points.
BASE_SCORE = 50
FEE_MAX_POINTS = 30
FEATURE_YES_POINTS = 5
FEATURE_NO_POINTS = -15
NEEDS_CHECK_PENALTY = -15
ADAPTER_POINTS = {"available": 5, "planned": 2, "none": 0}


@dataclass
class _Eval:
    provider: Provider
    hard_no: list[Reason] = field(default_factory=list)
    checks: list[Reason] = field(default_factory=list)

    @property
    def status(self) -> Status:
        if self.hard_no:
            return "not_eligible"
        return "needs_check" if self.checks else "eligible"


def _entity_value(provider: Provider, answers: Answers) -> tuple[Tri | None, str | None, bool]:
    """Entity eligibility with country overrides; ``None`` means the answer was skipped."""
    if answers.entity is None:
        return None, None, False
    value: Tri = provider.entity.get(answers.entity, "check")
    source, inherited = provider.source_for("entity")
    override = provider.entity_overrides.get(answers.country or "")
    if override is not None:
        overridden = getattr(override, answers.entity)
        if overridden is not None:
            value = overridden
            if override.source:
                source, inherited = override.source, False
    return value, source, inherited


def _country_value(provider: Provider, answers: Answers) -> Tri | None:
    if answers.country is None:
        return None
    rule = provider.countries
    if rule.mode == "list":
        if answers.country in rule.known_yes:
            return "yes"
        if answers.country in rule.known_no:
            return "no"
    return rule.default


def _evaluate(provider: Provider, answers: Answers) -> _Eval:
    ev = _Eval(provider)

    entity, entity_source, _ = _entity_value(provider, answers)
    if entity is None:
        ev.checks.append(
            Reason(
                code="entity_unknown",
                message_key="match.reason.entity_unknown",
                source_url=entity_source or provider.source_for("entity")[0],
            )
        )
    elif entity == "no":
        ev.hard_no.append(
            Reason(
                code="entity_no",
                message_key="match.reason.entity_no",
                params={"entity": f"t:match.entity.{answers.entity}"},
                source_url=entity_source,
            )
        )
    elif entity == "check":
        ev.checks.append(
            Reason(
                code="entity_check",
                message_key="match.reason.entity_check",
                params={"entity": f"t:match.entity.{answers.entity}"},
                source_url=entity_source,
            )
        )

    country = _country_value(provider, answers)
    country_source = provider.source_for("countries")[0]
    if country is None:
        ev.checks.append(
            Reason(
                code="country_unknown",
                message_key="match.reason.country_unknown",
                source_url=country_source,
            )
        )
    elif country == "no":
        ev.hard_no.append(
            Reason(
                code="country_no",
                message_key="match.reason.country_no",
                params={"country": answers.country or ""},
                source_url=country_source,
            )
        )
    elif country == "check":
        ev.checks.append(
            Reason(
                code="country_check",
                message_key="match.reason.country_check",
                params={"country": answers.country or ""},
                source_url=country_source,
            )
        )

    product_source = provider.source_for("products")[0]
    for product in answers.sells:
        value = provider.products.get(product, "check")
        if value == "no":
            ev.hard_no.append(
                Reason(
                    code="product_no",
                    message_key="match.reason.product_no",
                    params={"product": f"t:match.product.{product}"},
                    source_url=product_source,
                )
            )
        elif value == "check":
            ev.checks.append(
                Reason(
                    code="product_check",
                    message_key="match.reason.product_check",
                    params={"product": f"t:match.product.{product}"},
                    source_url=product_source,
                )
            )
    return ev


def _needed_features(answers: Answers) -> tuple[str, ...]:
    needed: list[str] = []
    if answers.billing in ("subscription", "both"):
        needed.append("subscriptions")
    if answers.needs_license_keys:
        needed.append("license_keys")
    return tuple(needed)


def _score(
    ev: _Eval, answers: Answers, fee: FeeBreakdown, cheapest_minor: int
) -> tuple[int, list[Reason]]:
    provider = ev.provider
    reasons: list[Reason] = []
    score = BASE_SCORE

    # An approximate fee leaves out part of the real fee (see match/fees.py), so it must not win
    # the "cheapest" comparison: it gets a neutral half score and is excluded from the baseline.
    quote_only = fee.approximate_reason is not None and "quote_only" in fee.approximate_reason
    if fee.approximate:
        points = FEE_MAX_POINTS // 2
        fee_key = "match.score.fee_quote" if quote_only else "match.score.fee_approx"
    else:
        fee_minor = fee.provider_fee.amount
        points = round(FEE_MAX_POINTS * cheapest_minor / fee_minor) if fee_minor else FEE_MAX_POINTS
        fee_key = "match.score.fee"
    score += points
    reasons.append(
        Reason(
            code="fee_score",
            message_key=fee_key,
            points=points,
            params={}
            if quote_only
            else {
                "keep": f"money:{fee.you_keep.amount}:{fee.you_keep.currency}",
                "fee": f"money:{fee.provider_fee.amount}:{fee.provider_fee.currency}",
            },
            source_url=provider.source_for("fees")[0],
        )
    )

    features_source = provider.source_for("features")[0]
    for feature in _needed_features(answers):
        value = provider.features.get(feature, "check")
        if value == "yes":
            score += FEATURE_YES_POINTS
            reasons.append(
                Reason(
                    code="feature_yes",
                    message_key="match.score.feature_yes",
                    points=FEATURE_YES_POINTS,
                    params={"feature": f"t:match.feature.{feature}"},
                    source_url=features_source,
                )
            )
        elif value == "no":
            score += FEATURE_NO_POINTS
            reasons.append(
                Reason(
                    code="feature_no",
                    message_key="match.score.feature_no",
                    points=FEATURE_NO_POINTS,
                    params={"feature": f"t:match.feature.{feature}"},
                    source_url=features_source,
                )
            )
        else:
            reasons.append(
                Reason(
                    code="feature_check",
                    message_key="match.score.feature_check",
                    points=0,
                    params={"feature": f"t:match.feature.{feature}"},
                    source_url=features_source,
                )
            )

    bonus = ADAPTER_POINTS[provider.adapter_status]
    if bonus:
        score += bonus
        reasons.append(
            Reason(
                code="adapter",
                message_key=f"match.score.adapter_{provider.adapter_status}",
                points=bonus,
            )
        )
    if ev.status == "needs_check":
        score += NEEDS_CHECK_PENALTY
        reasons.append(
            Reason(
                code="needs_check_penalty",
                message_key="match.score.needs_check",
                points=NEEDS_CHECK_PENALTY,
            )
        )
    return max(0, min(100, score)), reasons


def recommend(answers: Answers, data: ProviderData | None = None) -> Recommendation:
    """Rank every provider for ``answers``. Pure and deterministic."""
    data = data or load_provider_data()
    evals = [_evaluate(p, answers) for p in data.providers]
    fees = {e.provider.id: compute_fee(data, e.provider, answers.price) for e in evals}

    candidates = [e for e in evals if e.status != "not_eligible"]
    positive = [
        fees[e.provider.id].provider_fee.amount
        for e in candidates
        if not fees[e.provider.id].approximate
    ]
    cheapest = min((f for f in positive if f > 0), default=1)

    advice = None
    if answers.tax_handling == "unsure":
        available = {
            role: any(e.status != "not_eligible" for e in evals if e.provider.role == role)
            for role in ("merchant_of_record", "processor")
        }
        advice = make_advice(
            answers,
            available,  # type: ignore[arg-type]
            [
                Candidate(e.provider.id, e.provider.role, e.status, fees[e.provider.id])
                for e in evals
            ],
            data,
        )

    matches: list[ProviderMatch] = []
    for ev in evals:
        provider = ev.provider
        fee = fees[provider.id]
        common = {
            "provider_id": provider.id,
            "name": provider.name,
            "role": provider.role,
            "adapter_status": provider.adapter_status,
            "review_time": provider.review_time,
            "fee": fee,
        }
        if ev.status == "not_eligible":
            matches.append(
                ProviderMatch(
                    **common,
                    status="not_eligible",
                    section="not_available",
                    reasons=tuple(ev.hard_no),
                    main_reason=ev.hard_no[0],
                    verify_url=ev.hard_no[0].source_url,
                )
            )
            continue
        fit, score_reasons = _score(ev, answers, fee, cheapest)
        if advice is not None and provider.role == ROLE_FOR[advice.recommended]:
            fit = min(100, fit + TAX_ADVICE_BONUS)
            score_reasons.append(
                Reason(
                    code="tax_advice",
                    message_key="match.score.tax_advice",
                    points=TAX_ADVICE_BONUS,
                    params={"model": f"t:match.tax.model.{advice.recommended}"},
                )
            )
        section: Section = (
            "other_model"
            if answers.tax_handling != "unsure" and provider.role != ROLE_FOR[answers.tax_handling]
            else "main"
        )
        reasons = list(ev.checks) + score_reasons
        if section == "other_model":
            reasons.insert(
                0,
                Reason(
                    code="other_model",
                    message_key=f"match.reason.other_model_{provider.role}",
                ),
            )
        matches.append(
            ProviderMatch(
                **common,
                status=ev.status,
                section=section,
                fit=fit,
                reasons=tuple(reasons),
                verify_url=ev.checks[0].source_url if ev.checks else None,
            )
        )

    def order(m: ProviderMatch) -> tuple[int, int, int, str]:
        assert m.fee is not None
        return (
            0 if m.status == "eligible" else 1,
            -(m.fit or 0),
            m.fee.provider_fee.amount,
            m.provider_id,
        )

    main = tuple(sorted((m for m in matches if m.section == "main"), key=order))
    other_model = tuple(sorted((m for m in matches if m.section == "other_model"), key=order))
    not_available = tuple(
        sorted((m for m in matches if m.section == "not_available"), key=lambda m: m.provider_id)
    )
    return Recommendation(
        answers=answers,
        best=main[0].provider_id if main else None,
        main=main,
        other_model=other_model,
        not_available=not_available,
        excluded=tuple(
            ExcludedProvider(provider_id=x.id, name=x.name, reason=x.reason, source=x.source)
            for x in data.excluded
        ),
        verified_at=data.verified_at,
        tax_advice=advice,
    )

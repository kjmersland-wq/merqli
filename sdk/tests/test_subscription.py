from itertools import product as cartesian

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError as PydanticValidationError

from merqli import SUBSCRIPTION_STATUSES, Subscription, can_transition

STATUSES = [
    "incomplete",
    "trialing",
    "active",
    "past_due",
    "unpaid",
    "paused",
    "canceled",
]


def sub(**kw: object) -> Subscription:
    base: dict[str, object] = {
        "id": "sub_1",
        "provider": "testing",
        "customer_id": "cus_1",
        "status": "active",
    }
    return Subscription.model_validate({**base, **kw})


def test_there_are_exactly_seven_statuses_in_the_documented_order() -> None:
    assert list(SUBSCRIPTION_STATUSES) == STATUSES


@pytest.mark.parametrize("bad", ["incomplete_expired", "cancelled", "ACTIVE", "", "ended", None])
def test_unknown_status_is_rejected(bad: object) -> None:
    with pytest.raises(PydanticValidationError):
        sub(status=bad)


@pytest.mark.parametrize("status", STATUSES)
def test_every_status_is_constructible_with_default_flags(status: str) -> None:
    s = sub(status=status)
    assert s.status == status
    assert (not s.cancel_at_period_end) and (not s.pause_at_period_end)
    assert s.is_terminal == (status == "canceled")


def test_scheduled_cancel_is_a_flag_and_status_stays_active() -> None:
    s = sub(cancel_at_period_end=True)
    assert s.status == "active" and s.cancel_at_period_end and not s.is_terminal


@given(
    st.sampled_from(STATUSES),
    st.booleans(),
    st.booleans(),
)
def test_status_flag_invariants(status: str, cancel_flag: bool, pause_flag: bool) -> None:
    violates = (status == "canceled" and (cancel_flag or pause_flag)) or (
        status == "paused" and pause_flag
    )
    if violates:
        with pytest.raises(PydanticValidationError):
            sub(status=status, cancel_at_period_end=cancel_flag, pause_at_period_end=pause_flag)
    else:
        s = sub(status=status, cancel_at_period_end=cancel_flag, pause_at_period_end=pause_flag)
        assert s.cancel_at_period_end is cancel_flag


def test_canceled_is_terminal_in_the_transition_table() -> None:
    for new in STATUSES:
        assert can_transition("canceled", new) is (new == "canceled")  # type: ignore[arg-type]
    for old, new in cartesian(STATUSES, STATUSES):
        if old != "canceled":
            assert can_transition(old, new)  # type: ignore[arg-type]


def test_period_must_not_run_backwards() -> None:
    with pytest.raises(PydanticValidationError):
        sub(current_period_start="2026-02-01T00:00:00Z", current_period_end="2026-01-01T00:00:00Z")


def test_quantity_must_be_a_positive_int() -> None:
    for bad in (0, -1, 1.5, True):
        with pytest.raises(PydanticValidationError):
            sub(quantity=bad)


def test_round_trip_and_raw_is_untouched() -> None:
    raw = {"id": "sub_1", "status": "active", "nested": {"a": [1, 2, 3]}}
    s = sub(raw=raw, cancel_at_period_end=True, current_period_end="2026-03-01T00:00:00+01:00")
    assert s.raw == raw
    assert (
        s.current_period_end is not None and s.current_period_end.utcoffset().total_seconds() == 0
    )  # type: ignore[union-attr]
    assert Subscription.model_validate_json(s.model_dump_json()) == s
    assert Subscription.model_validate(s.model_dump()) == s

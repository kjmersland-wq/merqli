import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from merqli import WebhookEvent
from merqli.errors import (
    MerqliError,
    WebhookError,
    WebhookFormatError,
    WebhookSignatureError,
    WebhookTimestampError,
)
from merqli.testing import SIGNING_PROVIDERS, generate_webhook_secret, sign_webhook
from merqli.webhooks import verify_webhook

NOW = 1_700_000_000
PAYLOAD = {"id": "evt_1", "event_id": "evt_1", "type": "x", "created": NOW}


@pytest.mark.parametrize("provider", SIGNING_PROVIDERS)
def test_roundtrip_for_every_scheme(provider: str) -> None:
    secret = generate_webhook_secret(provider, seed=1)  # type: ignore[arg-type]
    signed = sign_webhook(provider, PAYLOAD, secret, timestamp=NOW)  # type: ignore[arg-type]
    event = verify_webhook(provider, signed.body, signed.headers, secret, now=NOW)
    assert isinstance(event, WebhookEvent)
    assert event.provider == provider
    assert event.idempotency_key.startswith(f"{provider}:")
    assert event.raw["type"] == "x"


@pytest.mark.parametrize("provider", SIGNING_PROVIDERS)
def test_wrong_secret_and_missing_header(provider: str) -> None:
    secret = generate_webhook_secret(provider, seed=1)  # type: ignore[arg-type]
    other = generate_webhook_secret(provider, seed=2)  # type: ignore[arg-type]
    signed = sign_webhook(provider, PAYLOAD, secret, timestamp=NOW)  # type: ignore[arg-type]
    with pytest.raises(WebhookSignatureError):
        verify_webhook(provider, signed.body, signed.headers, other, now=NOW)
    with pytest.raises(WebhookFormatError) as exc:
        verify_webhook(provider, signed.body, {}, secret, now=NOW)
    assert exc.value.status_code == 400


@pytest.mark.parametrize("provider", SIGNING_PROVIDERS)
def test_header_names_are_case_insensitive(provider: str) -> None:
    secret = generate_webhook_secret(provider, seed=3)  # type: ignore[arg-type]
    signed = sign_webhook(provider, PAYLOAD, secret, timestamp=NOW)  # type: ignore[arg-type]
    upper = {k.upper(): v for k, v in signed.headers.items()}
    pairs = list(upper.items())  # also accepts an iterable of pairs (e.g. multi-dict items())
    assert verify_webhook(provider, signed.body, upper, secret, now=NOW)
    assert verify_webhook(provider, signed.body, pairs, secret, now=NOW)


def test_str_body_is_refused() -> None:
    signed = sign_webhook("stripe", PAYLOAD, "whsec_x", timestamp=NOW)
    with pytest.raises(TypeError, match="raw request bytes"):
        verify_webhook("stripe", signed.body.decode(), signed.headers, "whsec_x", now=NOW)


def test_reserialized_body_fails() -> None:
    """Parsing then re-dumping the JSON changes bytes: why the raw body is mandatory."""
    secret = "whsec_x"
    signed = sign_webhook("stripe", PAYLOAD, secret, timestamp=NOW)
    reserialized = json.dumps(json.loads(signed.body)).encode()
    assert reserialized != signed.body
    with pytest.raises(WebhookSignatureError):
        verify_webhook("stripe", reserialized, signed.headers, secret, now=NOW)


def test_malformed_headers() -> None:
    for header in ("", "garbage", "t=abc,v1=00", "t=1", "v1=00"):
        with pytest.raises(WebhookFormatError):
            verify_webhook("stripe", b"{}", {"Stripe-Signature": header}, "s", now=NOW)
    with pytest.raises(WebhookFormatError):
        verify_webhook("paddle", b"{}", {"Paddle-Signature": "ts=1"}, "s", now=NOW)
    bad_ts = {"webhook-id": "m", "webhook-timestamp": "yesterday", "webhook-signature": "v1,AA=="}
    with pytest.raises(WebhookFormatError):
        verify_webhook("dodo", b"{}", bad_ts, "whsec_AAAA", now=NOW)


def test_valid_signature_but_non_json_body_is_a_format_error() -> None:
    signed = sign_webhook("freemius", b"not json", "k")
    with pytest.raises(WebhookFormatError):
        verify_webhook("freemius", signed.body, signed.headers, "k")
    signed = sign_webhook("freemius", b"[1,2]", "k")
    with pytest.raises(WebhookFormatError):
        verify_webhook("freemius", signed.body, signed.headers, "k")


def test_custom_tolerance_and_disabled_tolerance() -> None:
    secret = "whsec_x"
    signed = sign_webhook("stripe", PAYLOAD, secret, timestamp=NOW)
    with pytest.raises(WebhookTimestampError):
        verify_webhook("stripe", signed.body, signed.headers, secret, tolerance=5, now=NOW + 6)
    assert verify_webhook(
        "stripe", signed.body, signed.headers, secret, tolerance=None, now=NOW + 10**6
    )
    with pytest.raises(ValueError):
        verify_webhook("stripe", signed.body, signed.headers, secret, tolerance=0, now=NOW)


def test_empty_secret_is_a_configuration_error_not_a_401() -> None:
    signed = sign_webhook("stripe", PAYLOAD, "whsec_x", timestamp=NOW)
    with pytest.raises(ValueError, match="empty"):
        verify_webhook("stripe", signed.body, signed.headers, "", now=NOW)


def test_idempotency_key_always_set_and_stable() -> None:
    secret = "k"
    body = {"no_id_here": True}
    signed = sign_webhook("freemius", body, secret)
    a = verify_webhook("freemius", signed.body, signed.headers, secret)
    b = verify_webhook("freemius", signed.body, signed.headers, secret)
    assert a.id is None
    assert a.idempotency_key == b.idempotency_key
    assert a.idempotency_key.startswith("freemius:sha256:")
    # Redelivery of the same Stripe event gets the same key even with a fresh timestamp.
    s1 = sign_webhook("stripe", PAYLOAD, "whsec_x", timestamp=NOW)
    s2 = sign_webhook("stripe", PAYLOAD, "whsec_x", timestamp=NOW + 60)
    k1 = verify_webhook("stripe", s1.body, s1.headers, "whsec_x", now=NOW).idempotency_key
    k2 = verify_webhook("stripe", s2.body, s2.headers, "whsec_x", now=NOW + 60).idempotency_key
    assert k1 == k2


def test_mapper_hook_receives_verified_payload() -> None:
    seen: list[dict[str, object]] = []

    def mapper(payload: dict[str, object]) -> WebhookEvent:
        seen.append(payload)
        return WebhookEvent(provider="stripe", type="unknown", idempotency_key="stripe:mapped")

    signed = sign_webhook("stripe", PAYLOAD, "whsec_x", timestamp=NOW)
    event = verify_webhook(
        "stripe",
        signed.body,
        signed.headers,
        "whsec_x",
        now=NOW,
        mapper=mapper,  # type: ignore[arg-type]
    )
    assert event.idempotency_key == "stripe:mapped"
    assert seen == [PAYLOAD]


def test_unknown_provider() -> None:
    with pytest.raises(ValueError, match="no webhook scheme"):
        verify_webhook("lemonsqueezy", b"{}", {}, "s")


def test_errors_never_leak_secret_or_signature() -> None:
    secret = "whsec_SUPERSECRETVALUE"
    signed = sign_webhook("stripe", PAYLOAD, secret, timestamp=NOW)
    sig = signed.headers["Stripe-Signature"].split("v1=")[1]
    for call in (
        lambda: verify_webhook("stripe", signed.body + b" ", signed.headers, secret, now=NOW),
        lambda: verify_webhook("stripe", signed.body, signed.headers, secret, now=NOW + 9999),
    ):
        with pytest.raises(WebhookError) as exc:
            call()
        text = f"{exc.value!s} {exc.value!r}"
        assert secret not in text and sig not in text and "SUPERSECRET" not in text
        assert isinstance(exc.value, MerqliError)
        assert exc.value.status_code in (400, 401)


def test_polar_tries_both_key_schemes() -> None:
    legacy = "whsec_legacy_not_base64!"
    signed = sign_webhook("polar", PAYLOAD, legacy, timestamp=NOW, legacy_key=True)
    assert verify_webhook("polar", signed.body, signed.headers, legacy, now=NOW)
    modern = generate_webhook_secret("polar", seed=9)
    signed = sign_webhook("polar", PAYLOAD, modern, timestamp=NOW)
    assert verify_webhook("polar", signed.body, signed.headers, modern, now=NOW)


def test_svix_prefixed_headers_are_accepted() -> None:
    secret = generate_webhook_secret("dodo", seed=4)
    signed = sign_webhook("dodo", PAYLOAD, secret, timestamp=NOW)
    renamed = {k.replace("webhook-", "svix-"): v for k, v in signed.headers.items()}
    assert verify_webhook("dodo", signed.body, renamed, secret, now=NOW)


@given(
    st.sampled_from(SIGNING_PROVIDERS),
    st.dictionaries(st.text(min_size=1, max_size=8), st.integers(), max_size=5),
    st.integers(min_value=0, max_value=10),
)
def test_property_signed_then_flipped_byte_never_verifies(
    provider: str, payload: dict[str, int], index: int
) -> None:
    secret = generate_webhook_secret(provider, seed=5)  # type: ignore[arg-type]
    signed = sign_webhook(provider, payload, secret, timestamp=NOW)  # type: ignore[arg-type]
    assert verify_webhook(provider, signed.body, signed.headers, secret, now=NOW)
    body = bytearray(signed.body)
    body[index % len(body)] ^= 0x01
    with pytest.raises(WebhookError):
        verify_webhook(provider, bytes(body), signed.headers, secret, now=NOW)

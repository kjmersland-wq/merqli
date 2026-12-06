"""Fixed signature vectors, cross-checked against each provider's reference implementation.

Sources (vectors computed with these libraries, pinned versions noted):
* Stripe: ``stripe`` 17.1.0 ``WebhookSignature._compute_signature``; scheme documented at
  https://docs.stripe.com/webhooks#verify-manually (signed payload ``{t}.{body}``).
* Standard Webhooks (Dodo, Polar): the example in the ``standard-webhooks`` README
  (https://github.com/standard-webhooks/standard-webhooks), reproduced with ``standardwebhooks``
  1.4.2. Spec: https://www.standardwebhooks.com
* Polar legacy key: ``standardwebhooks`` 1.4.2 with the base64 of the UTF-8 secret bytes.
* Paddle: accepted by ``paddle-python-sdk`` 1.20.0 ``Verifier`` (tampered body rejected); scheme at
  https://developer.paddle.com/webhooks/signature-verification (``{ts}:{body}``, ``h1`` hex).
* Freemius: ``openssl dgst -sha256 -hmac <secret>`` over the body; Freemius signs the body only.
Neither Stripe, Paddle nor Freemius publish a fixed secret+signature pair in their docs.
"""

import pytest

from merqli.errors import WebhookSignatureError, WebhookTimestampError
from merqli.webhooks import (
    verify_freemius,
    verify_paddle,
    verify_standard_webhook,
    verify_stripe,
    verify_webhook,
)

STRIPE_BODY = b'{"id":"evt_test_1","object":"event","type":"customer.updated","created":1700000000}'
STRIPE_SECRET = "whsec_test_secret_0123456789"
STRIPE_HEADER = "t=1700000000,v1=7f21c43f5aaf4aa9b2f9e5d86947267bd39980259f7f6b23c01dd9dae307733d"

SW_BODY = b'{"test": 2432232314}'
SW_SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
SW_HEADERS = {
    "webhook-id": "msg_p5jXN8AQM9LWM0D4loKWxJek",
    "webhook-timestamp": "1614265330",
    "webhook-signature": "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE=",
}

POLAR_LEGACY_SECRET = "whsec_polar_legacy_secret"
POLAR_LEGACY_HEADERS = {
    "webhook-id": "msg_polar_1",
    "webhook-timestamp": "1700000000",
    "webhook-signature": "v1,JNgyfEQLZuIZF334WvOD9KUM+JNNa4ftFcfG35yk2+c=",
}

PADDLE_BODY = (
    b'{"event_id":"evt_01","event_type":"transaction.completed",'
    b'"occurred_at":"2023-11-14T22:13:20.000000Z","data":{}}'
)
PADDLE_SECRET = "pdl_ntfset_test_secret_key"
PADDLE_HEADER = "ts=1700000000;h1=7b4f1210691088bb48b828e7fe6097d383245e2d1d73bbc86176d050df323f9c"

FREEMIUS_BODY = b'{"id":7,"type":"license.created","created":"2023-11-14T22:13:20Z"}'
FREEMIUS_SECRET = "sk_test_product_secret"
FREEMIUS_SIG = "7a57e94f771469ebdee79e75704fd33aa27c57d5d96ad4aa8088649c08dbb701"


def test_stripe_vector() -> None:
    event = verify_stripe(
        STRIPE_BODY, {"Stripe-Signature": STRIPE_HEADER}, STRIPE_SECRET, now=1700000100
    )
    assert event.provider == "stripe"
    assert event.type == "unknown"  # mapping arrives with the Stripe adapter (Milestone 4)
    assert event.id == "evt_test_1"
    assert event.idempotency_key == "stripe:evt_test_1"
    assert event.occurred_at is not None and event.occurred_at.year == 2023
    assert event.raw["type"] == "customer.updated"


def test_standard_webhooks_readme_vector_for_dodo() -> None:
    event = verify_standard_webhook(
        SW_BODY, SW_HEADERS, SW_SECRET, provider="dodo", now=1614265330 + 10
    )
    assert event.provider == "dodo"
    assert event.idempotency_key == "dodo:msg_p5jXN8AQM9LWM0D4loKWxJek"


def test_standard_webhooks_vector_for_polar_uses_same_key_scheme() -> None:
    event = verify_webhook("polar", SW_BODY, SW_HEADERS, SW_SECRET, now=1614265330)
    assert event.provider == "polar"


def test_polar_legacy_key_vector() -> None:
    event = verify_webhook(
        "polar", SW_BODY, POLAR_LEGACY_HEADERS, POLAR_LEGACY_SECRET, now=1700000000
    )
    assert event.idempotency_key == "polar:msg_polar_1"


def test_legacy_key_is_not_accepted_for_dodo() -> None:
    with pytest.raises(ValueError):  # not a base64 secret: a configuration error, not a 401
        verify_webhook("dodo", SW_BODY, POLAR_LEGACY_HEADERS, POLAR_LEGACY_SECRET, now=1700000000)


def test_paddle_vector() -> None:
    event = verify_paddle(
        PADDLE_BODY, {"Paddle-Signature": PADDLE_HEADER}, PADDLE_SECRET, now=1700000000
    )
    assert event.idempotency_key == "paddle:evt_01"
    assert event.occurred_at is not None and event.occurred_at.isoformat().startswith("2023-11-14")


def test_paddle_vector_with_rotated_signatures() -> None:
    header = "ts=1700000000;h1=" + "0" * 64 + ";h1=" + PADDLE_HEADER.split("h1=")[1]
    assert verify_paddle(PADDLE_BODY, {"paddle-signature": header}, PADDLE_SECRET, now=1700000000)


def test_freemius_vector() -> None:
    event = verify_freemius(FREEMIUS_BODY, {"X-Signature": FREEMIUS_SIG}, FREEMIUS_SECRET)
    assert event.idempotency_key == "freemius:7"
    assert event.id == "7"


@pytest.mark.parametrize(
    ("provider", "body", "headers", "secret", "now"),
    [
        ("stripe", STRIPE_BODY, {"Stripe-Signature": STRIPE_HEADER}, STRIPE_SECRET, 1700000000),
        ("dodo", SW_BODY, SW_HEADERS, SW_SECRET, 1614265330),
        ("paddle", PADDLE_BODY, {"Paddle-Signature": PADDLE_HEADER}, PADDLE_SECRET, 1700000000),
        ("freemius", FREEMIUS_BODY, {"X-Signature": FREEMIUS_SIG}, FREEMIUS_SECRET, None),
    ],
)
def test_tampered_body_is_rejected(
    provider: str, body: bytes, headers: dict[str, str], secret: str, now: int | None
) -> None:
    with pytest.raises(WebhookSignatureError):
        verify_webhook(provider, body + b" ", headers, secret, now=now)


@pytest.mark.parametrize(
    ("provider", "body", "headers", "secret", "signed_at"),
    [
        ("stripe", STRIPE_BODY, {"Stripe-Signature": STRIPE_HEADER}, STRIPE_SECRET, 1700000000),
        ("dodo", SW_BODY, SW_HEADERS, SW_SECRET, 1614265330),
        ("paddle", PADDLE_BODY, {"Paddle-Signature": PADDLE_HEADER}, PADDLE_SECRET, 1700000000),
    ],
)
def test_expired_and_future_timestamps_are_rejected(
    provider: str, body: bytes, headers: dict[str, str], secret: str, signed_at: int
) -> None:
    with pytest.raises(WebhookTimestampError) as old:
        verify_webhook(provider, body, headers, secret, now=signed_at + 301)
    assert old.value.age_seconds == 301
    with pytest.raises(WebhookTimestampError) as future:
        verify_webhook(provider, body, headers, secret, now=signed_at - 301)
    assert future.value.age_seconds == -301
    # Boundary: exactly the tolerance is still accepted.
    assert verify_webhook(provider, body, headers, secret, now=signed_at + 300)


def test_signature_is_checked_before_timestamp() -> None:
    # A forged message that is also old reports the signature problem, not the clock.
    with pytest.raises(WebhookSignatureError):
        verify_stripe(
            STRIPE_BODY + b" ", {"Stripe-Signature": STRIPE_HEADER}, STRIPE_SECRET, now=1800000000
        )

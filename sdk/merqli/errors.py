"""Typed error hierarchy.

Every error carries the provider name and the untouched provider response (``raw``) when there is
one. ``raw`` is deliberately left out of ``str()`` and ``repr()`` so API keys, webhook secrets and
license keys that may sit inside a response are never echoed into logs.
"""

from __future__ import annotations

from typing import Any


class MerqliError(Exception):
    """Base class for all Merqli errors."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        raw: Any = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.raw = raw
        self.status_code = status_code

    def __str__(self) -> str:
        return f"[{self.provider}] {self.message}" if self.provider else self.message

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(message={self.message!r}, provider={self.provider!r}, "
            f"status_code={self.status_code!r})"
        )


class AuthError(MerqliError):
    """Credentials were missing, invalid or lacked permission (HTTP 401/403)."""


class NotFoundError(MerqliError):
    """The requested object does not exist at the provider (HTTP 404)."""


class RateLimitedError(MerqliError):
    """The provider throttled the request (HTTP 429). ``retry_after`` is in seconds if known."""

    def __init__(
        self,
        message: str = "rate limited",
        *,
        retry_after: float | None = None,
        provider: str | None = None,
        raw: Any = None,
        status_code: int | None = 429,
    ) -> None:
        super().__init__(message, provider=provider, raw=raw, status_code=status_code)
        self.retry_after = retry_after


class UnsupportedError(MerqliError):
    """The provider does not support ``feature``. Raised instead of silently dropping options."""

    def __init__(
        self,
        feature: str,
        *,
        provider: str | None = None,
        raw: Any = None,
        message: str | None = None,
    ) -> None:
        who = provider or "this provider"
        super().__init__(message or f"{who} does not support {feature}", provider=provider, raw=raw)
        self.feature = feature


class ValidationError(MerqliError):
    """Input was rejected, either by us before sending or by the provider (HTTP 400/422)."""


class CurrencyMismatchError(ValidationError):
    """Two :class:`~merqli.Money` values in different currencies were combined or compared."""


class ProviderError(MerqliError):
    """The provider failed or returned something unexpected (HTTP 5xx or malformed response)."""


class WebhookError(MerqliError):
    """A webhook failed verification. Messages never contain the secret or any signature."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        raw: Any = None,
        status_code: int | None = 401,
    ) -> None:
        super().__init__(message, provider=provider, raw=raw, status_code=status_code)


class WebhookFormatError(WebhookError):
    """Headers are missing or malformed, or the verified body is not a JSON object (HTTP 400)."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        raw: Any = None,
        status_code: int | None = 400,
    ) -> None:
        super().__init__(message, provider=provider, raw=raw, status_code=status_code)


class WebhookSignatureError(WebhookError):
    """No signature in the request matched the body (tampered, wrong secret or wrong endpoint)."""


class WebhookTimestampError(WebhookError):
    """The signed timestamp is outside the tolerance window (possible replay).

    ``age_seconds`` is positive for old messages and negative for messages dated in the future.
    """

    def __init__(
        self,
        message: str,
        *,
        age_seconds: float,
        tolerance: float,
        provider: str | None = None,
    ) -> None:
        super().__init__(message, provider=provider)
        self.age_seconds = age_seconds
        self.tolerance = tolerance

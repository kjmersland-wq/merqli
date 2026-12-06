"""Provider interface and (from Milestone 3) one subpackage per adapter."""

from merqli.providers.base import REQUIRED_CAPABILITY, Provider, ensure_supported

__all__ = ["REQUIRED_CAPABILITY", "Provider", "ensure_supported"]

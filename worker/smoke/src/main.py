"""Cloudflare Python Worker entrypoint (ASGI)."""

from app import app
from workers import asgi

Default = asgi.entrypoint(app)

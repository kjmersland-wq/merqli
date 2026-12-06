"""Cloudflare Python Worker entrypoint (ASGI). Not runnable outside Workers: see ``app.py``."""

from app import app
from workers import asgi

Default = asgi.entrypoint(app)

"""Web backend (FastAPI + WebSocket) for PathFill AI."""

from __future__ import annotations

from pathfill.web.server import app, launch_web_server

__all__ = ["app", "launch_web_server"]

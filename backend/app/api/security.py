"""API dependencies for lightweight producer-route safeguards."""

from __future__ import annotations

from fastapi import Header, HTTPException, status

from backend.app.config import get_settings


def verify_producer_key(x_producer_key: str | None = Header(default=None, alias="X-Producer-Key")) -> None:
    """Require a valid producer API key for state-mutating producer actions."""
    expected_key = get_settings().producer_api_key.strip()
    if not expected_key:
        return
    if x_producer_key == expected_key:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Producer API key missing or invalid.",
    )


__all__ = ["verify_producer_key"]

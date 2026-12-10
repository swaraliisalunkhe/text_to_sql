"""Health and configuration status endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from ..config import get_config_status

router = APIRouter()


@router.get("/health")
def health_check() -> dict:
    """Return backend availability and safe configuration status."""
    return {
        "status": "ok",
        **get_config_status(),
    }

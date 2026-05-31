from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="trady-api",
        mode="read-only",
        time=datetime.now(timezone.utc).isoformat(),
    )

"""Liveness and readiness endpoints (P0.1 D13; ADR-016 Proposed).

Liveness never touches an external dependency. Readiness fails accurately when the
database is unreachable. Neither endpoint exposes hosts, versions, credentials or URLs.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import Engine

from pyrb.platform.db import check_database

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    status: str


class ReadinessResponse(BaseModel):
    status: str
    checks: dict[str, str]


@router.get("/healthz", response_model=LivenessResponse)
def liveness() -> LivenessResponse:
    """The process is running. Nothing else is asserted."""
    return LivenessResponse(status="ok")


@router.get(
    "/readyz",
    response_model=ReadinessResponse,
    responses={503: {"description": "A required dependency is unavailable"}},
)
def readiness(request: Request) -> ReadinessResponse:
    """Ready only if required dependencies respond.

    check_database raises InfrastructureError, which the centralized handler renders
    as a 503 problem+json document. No error handling is duplicated here.
    """
    engine: Engine = request.app.state.db_engine
    check_database(engine)
    return ReadinessResponse(status="ready", checks={"database": "ok"})

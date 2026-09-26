from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class SafeError(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    success: Literal[False]
    error: SafeError
    correlationId: UUID


class HealthStatus(BaseModel):
    status: Literal["alive", "ready"]


class HealthResponse(BaseModel):
    success: Literal[True]
    data: HealthStatus
    correlationId: UUID


ERROR_RESPONSES = {status: {"model": ErrorResponse} for status in (401, 403, 422, 500, 503)}

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.core.contracts import ERROR_RESPONSES, HealthResponse
from app.core.errors import unauthenticated
from app.modules.identity.tokens import Identity

router = APIRouter(prefix="/api/v1", tags=["foundation"], responses=ERROR_RESPONSES)
bearer = HTTPBearer(auto_error=False, description="Configured Keycloak RS256 access token.")


class Principal(BaseModel):
    id: UUID
    principalKind: Literal["HUMAN", "SERVICE"]
    authorizationVersion: str = Field(pattern=r"^[1-9][0-9]*$")


class IdentityResponse(BaseModel):
    success: Literal[True]
    data: Principal
    correlationId: UUID


def authenticated(
    request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Identity:
    if credentials is None:
        raise unauthenticated()
    return request.app.state.verifier.verify(credentials.credentials)


@router.get("/auth/me", response_model=IdentityResponse)
def me(request: Request, identity: Annotated[Identity, Depends(authenticated)]):
    principal = request.app.state.database.principal(identity)
    return dict(success=True, data=principal, correlationId=request.state.correlation_id)


@router.get("/admin/health", response_model=HealthResponse)
def administration(request: Request, identity: Annotated[Identity, Depends(authenticated)]):
    request.app.state.database.principal(identity, permission="system.health.read")
    request.app.state.database.ready()
    return dict(success=True, data={"status": "ready"}, correlationId=request.state.correlation_id)

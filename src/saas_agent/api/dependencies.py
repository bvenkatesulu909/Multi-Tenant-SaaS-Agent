from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel
from typing import Optional


class CurrentUser(BaseModel):
    user_id: str
    tenant_id: str
    email: str
    role: str


class CurrentTenant(BaseModel):
    tenant_id: str
    name: Optional[str] = None
    status: str = "active"


async def get_current_tenant(request: Request) -> CurrentTenant:
    """Extract current tenant from request state."""
    tenant_id = getattr(request.state, "tenant_id", None)

    if not tenant_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing tenant",
        )

    return CurrentTenant(tenant_id=tenant_id)


async def get_current_user(request: Request) -> CurrentUser:
    """Extract current user from request state."""
    tenant_id = getattr(request.state, "tenant_id", None)
    user_id = getattr(request.state, "user_id", None)

    if not tenant_id or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing user",
        )

    return CurrentUser(
        user_id=user_id,
        tenant_id=tenant_id,
        email=getattr(request.state, "email", ""),
        role=getattr(request.state, "role", "agent_user"),
    )


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Require admin role."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return user


def require_agent_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Require agent_admin or higher role."""
    if user.role not in ["admin", "agent_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Agent admin access required",
        )
    return user

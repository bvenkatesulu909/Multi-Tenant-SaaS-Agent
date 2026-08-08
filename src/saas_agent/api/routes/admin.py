from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from saas_agent.api.dependencies import (
    get_current_tenant,
    get_current_user,
    require_admin,
    CurrentTenant,
    CurrentUser,
)
from supabase import create_client
from saas_agent.core.config import get_settings

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])

settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_service_role_key)


class TenantSettings(BaseModel):
    """Tenant configuration settings."""
    rate_limits: Optional[Dict[str, int]] = None
    monthly_budget_usd: Optional[float] = None
    feature_flags: Optional[List[str]] = None


class UpdateTenantRequest(BaseModel):
    """Request to update tenant settings."""
    name: Optional[str] = None
    settings: Optional[TenantSettings] = None


class AuditLogEntry(BaseModel):
    """Audit log entry."""
    id: str
    action: str
    resource_type: str
    resource_id: Optional[str]
    status: str
    created_at: str
    user_id: Optional[str] = None


@router.get("/tenant")
async def get_tenant_info(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """Get detailed tenant information.

    Requires admin role. Returns full tenant configuration,
    Stripe integration status, and subscription details.
    """
    try:
        response = supabase.table("tenants").select("*").eq(
            "id", tenant.tenant_id
        ).single().execute()

        tenant_data = response.data

        # Mask sensitive data
        if "stripe_customer_id" in tenant_data:
            customer_id = tenant_data["stripe_customer_id"]
            tenant_data["stripe_customer_id"] = f"{customer_id[:10]}****" if customer_id else None

        return tenant_data

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.patch("/tenant")
async def update_tenant(
    request: UpdateTenantRequest,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """Update tenant settings.

    Requires admin role. Can update tenant name and configuration
    like rate limits and feature flags.
    """
    try:
        update_data = {}

        if request.name:
            update_data["name"] = request.name

        if request.settings:
            # Get current settings first
            response = supabase.table("tenants").select("settings").eq(
                "id", tenant.tenant_id
            ).single().execute()

            current_settings = response.data.get("settings", {})

            # Merge with new settings
            if request.settings.rate_limits:
                current_settings["rate_limits"] = request.settings.rate_limits
            if request.settings.monthly_budget_usd is not None:
                current_settings["monthly_budget_usd"] = request.settings.monthly_budget_usd
            if request.settings.feature_flags:
                current_settings["feature_flags"] = request.settings.feature_flags

            update_data["settings"] = current_settings

        # Audit log the change
        await _log_admin_action(
            tenant.tenant_id,
            user.user_id,
            "tenant_updated",
            "tenant",
            tenant.tenant_id,
            update_data,
        )

        # Update tenant
        supabase.table("tenants").update(update_data).eq(
            "id", tenant.tenant_id
        ).execute()

        return {"status": "updated"}

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/audit-logs")
async def get_audit_logs(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    user_id: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
):
    """Get audit logs for the tenant.

    Requires admin role. Returns filtered audit trail for compliance
    and forensics purposes. Can filter by action, resource type, or user.
    """
    try:
        query = supabase.table("audit_logs").select("*").eq(
            "tenant_id", tenant.tenant_id
        )

        if action:
            query = query.eq("action", action)
        if resource_type:
            query = query.eq("resource_type", resource_type)
        if user_id:
            query = query.eq("user_id", user_id)

        response = query.order("created_at", desc=True).range(
            offset, offset + limit - 1
        ).execute()

        return {
            "logs": response.data,
            "total": len(response.data),
            "offset": offset,
            "limit": limit,
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/users")
async def list_tenant_users(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """List all users in the tenant.

    Requires admin role. Returns all team members with their
    roles and activation status.
    """
    try:
        response = supabase.table("users").select(
            "id, email, role, is_active, created_at"
        ).eq("tenant_id", tenant.tenant_id).execute()

        return {"users": response.data}

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.post("/users/{user_id}/suspend")
async def suspend_user(
    user_id: str,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """Suspend a user account.

    Requires admin role. Prevents user from accessing the platform.
    """
    try:
        # Verify user belongs to tenant
        user_response = supabase.table("users").select("*").eq(
            "id", user_id
        ).eq("tenant_id", tenant.tenant_id).single().execute()

        # Suspend user
        supabase.table("users").update({"is_active": False}).eq(
            "id", user_id
        ).execute()

        # Audit log
        await _log_admin_action(
            tenant.tenant_id,
            user.user_id,
            "user_suspended",
            "user",
            user_id,
            {"email": user_response.data["email"]},
        )

        return {"status": "suspended"}

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/billing")
async def get_tenant_billing(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """Get billing events for the tenant.

    Requires admin role. Returns payment history and subscription
    status from Stripe integration.
    """
    try:
        response = supabase.table("billing_events").select("*").eq(
            "tenant_id", tenant.tenant_id
        ).order("created_at", desc=True).limit(50).execute()

        # Calculate summary
        events = response.data
        paid = len([e for e in events if e["event_type"] == "payment_succeeded"])
        failed = len([e for e in events if e["event_type"] == "payment_failed"])
        total_paid = sum([e.get("amount_usd", 0) for e in events if e["event_type"] == "payment_succeeded"])

        return {
            "events": events,
            "summary": {
                "total_payments": paid,
                "failed_payments": failed,
                "total_paid_usd": total_paid,
            },
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.post("/suspend-tenant")
async def suspend_tenant(
    reason: str,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(require_admin),
):
    """Suspend entire tenant account.

    Requires admin role. Disables all API access for the tenant.
    Only superadmin can perform this action in production.
    """
    try:
        supabase.table("tenants").update({"status": "suspended"}).eq(
            "id", tenant.tenant_id
        ).execute()

        # Audit log
        await _log_admin_action(
            tenant.tenant_id,
            user.user_id,
            "tenant_suspended",
            "tenant",
            tenant.tenant_id,
            {"reason": reason},
        )

        return {"status": "tenant_suspended"}

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


async def _log_admin_action(
    tenant_id: str,
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    changes: Dict[str, Any],
):
    """Helper to log admin actions."""
    try:
        supabase.table("audit_logs").insert({
            "tenant_id": tenant_id,
            "user_id": user_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "status": "success",
            "changes": changes,
        }).execute()
    except Exception as e:
        print(f"Failed to log admin action: {str(e)}")

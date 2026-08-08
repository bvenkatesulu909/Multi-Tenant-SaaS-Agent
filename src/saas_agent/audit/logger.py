from typing import Optional, Dict, Any
from datetime import datetime
from uuid import UUID
from enum import Enum


class AuditAction(str, Enum):
    """Audit action types."""
    AGENT_RUN_START = "agent_run_start"
    AGENT_RUN_COMPLETED = "agent_run_completed"
    AGENT_RUN_FAILED = "agent_run_failed"
    API_CALL = "api_call"
    AUTH_LOGIN = "auth_login"
    AUTH_LOGOUT = "auth_logout"
    API_KEY_CREATED = "api_key_created"
    API_KEY_DELETED = "api_key_deleted"
    SETTINGS_CHANGED = "settings_changed"
    USER_INVITED = "user_invited"
    USER_REMOVED = "user_removed"
    SUBSCRIPTION_CHANGED = "subscription_changed"
    PAYMENT_RECEIVED = "payment_received"


class AuditLogger:
    """Log audit events to Supabase audit_logs table."""

    def __init__(self, supabase_client=None):
        self.supabase = supabase_client

    async def log(
        self,
        tenant_id: str,
        action: AuditAction,
        resource_type: str,
        resource_id: Optional[str] = None,
        user_id: Optional[str] = None,
        changes: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
        status: str = "success",
        error_details: Optional[str] = None,
    ) -> bool:
        """Log an audit event."""
        if not self.supabase:
            return False

        try:
            payload = {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "action": action.value if isinstance(action, AuditAction) else action,
                "resource_type": resource_type,
                "resource_id": str(resource_id) if resource_id else None,
                "changes": changes,
                "ip_address": ip_address,
                "status": status,
                "error_details": error_details,
                "created_at": datetime.utcnow().isoformat(),
            }

            self.supabase.table("audit_logs").insert(payload).execute()
            return True

        except Exception as e:
            print(f"Error logging audit event: {str(e)}")
            return False

    async def log_agent_run(
        self,
        tenant_id: str,
        run_id: str,
        user_id: str,
        query: str,
        status: str,
        tokens_used: int,
        cost: float,
        execution_time_ms: float,
        error: Optional[str] = None,
    ) -> bool:
        """Log agent run completion."""
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.AGENT_RUN_COMPLETED if status == "completed" else AuditAction.AGENT_RUN_FAILED,
            resource_type="agent",
            resource_id=run_id,
            user_id=user_id,
            changes={
                "status": status,
                "tokens_used": tokens_used,
                "cost_usd": cost,
                "execution_time_ms": execution_time_ms,
                "query_length": len(query),
            },
            status="success" if status == "completed" else "failed",
            error_details=error,
        )

    async def log_api_call(
        self,
        tenant_id: str,
        user_id: str,
        method: str,
        endpoint: str,
        status_code: int,
        ip_address: Optional[str] = None,
        error: Optional[str] = None,
    ) -> bool:
        """Log API call."""
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.API_CALL,
            resource_type="api",
            resource_id=None,
            user_id=user_id,
            changes={
                "method": method,
                "endpoint": endpoint,
                "status_code": status_code,
            },
            ip_address=ip_address,
            status="success" if 200 <= status_code < 300 else "failed",
            error_details=error,
        )

    async def log_auth_event(
        self,
        tenant_id: str,
        user_id: str,
        action: AuditAction,
        ip_address: Optional[str] = None,
        status: str = "success",
    ) -> bool:
        """Log authentication event."""
        return await self.log(
            tenant_id=tenant_id,
            action=action,
            resource_type="auth",
            user_id=user_id,
            ip_address=ip_address,
            status=status,
        )

    async def log_api_key_event(
        self,
        tenant_id: str,
        user_id: str,
        action: AuditAction,
        api_key_prefix: str,
    ) -> bool:
        """Log API key management event."""
        return await self.log(
            tenant_id=tenant_id,
            action=action,
            resource_type="api_key",
            resource_id=api_key_prefix,
            user_id=user_id,
            changes={"key_prefix": api_key_prefix},
        )

    async def log_settings_change(
        self,
        tenant_id: str,
        user_id: str,
        setting_name: str,
        old_value: Any,
        new_value: Any,
    ) -> bool:
        """Log settings change."""
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.SETTINGS_CHANGED,
            resource_type="settings",
            user_id=user_id,
            changes={
                "setting": setting_name,
                "old_value": old_value,
                "new_value": new_value,
            },
        )

    async def log_user_management(
        self,
        tenant_id: str,
        user_id: str,
        action: AuditAction,
        target_email: str,
    ) -> bool:
        """Log user invite/removal."""
        return await self.log(
            tenant_id=tenant_id,
            action=action,
            resource_type="user",
            user_id=user_id,
            changes={"email": target_email},
        )

    async def log_billing_event(
        self,
        tenant_id: str,
        event_type: str,
        amount: float,
        description: Optional[str] = None,
    ) -> bool:
        """Log billing event."""
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.PAYMENT_RECEIVED if "payment" in event_type else AuditAction.SUBSCRIPTION_CHANGED,
            resource_type="billing",
            changes={
                "event_type": event_type,
                "amount_usd": amount,
                "description": description,
            },
        )

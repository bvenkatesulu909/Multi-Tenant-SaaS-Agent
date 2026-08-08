from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from datetime import datetime, date
from saas_agent.api.dependencies import get_current_tenant, get_current_user, CurrentTenant, CurrentUser
from supabase import create_client
from saas_agent.core.config import get_settings

router = APIRouter(prefix="/api/v1/usage", tags=["Usage"])

settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_service_role_key)


class UsageMetrics(BaseModel):
    """Current month usage metrics."""
    tenant_id: str
    billing_period: str
    api_calls: int
    tokens_consumed: int
    total_cost_usd: float


class CostBreakdown(BaseModel):
    """Cost breakdown by day."""
    period_days: int
    total_cost_usd: float
    daily_costs: dict
    average_daily_cost: float


class BillingInfo(BaseModel):
    """Tenant billing information."""
    tenant_id: str
    monthly_budget_usd: float
    current_spending_usd: float
    remaining_budget_usd: float
    usage_percentage: float
    billing_period: str


@router.get("/metrics", response_model=UsageMetrics)
async def get_usage_metrics(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
):
    """Get current month's usage metrics.

    Returns API calls, tokens consumed, and cost for the current
    billing period.
    """
    try:
        today = date.today()
        first_day = today.replace(day=1).isoformat()

        try:
            response = supabase.table("usage_metrics").select("*").eq(
                "tenant_id", tenant.tenant_id
            ).eq("billing_period", first_day).single().execute()

            return UsageMetrics(**response.data)
        except Exception:
            # No metrics yet for this period
            return UsageMetrics(
                tenant_id=tenant.tenant_id,
                billing_period=first_day,
                api_calls=0,
                tokens_consumed=0,
                total_cost_usd=0.0,
            )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/cost", response_model=CostBreakdown)
async def get_usage_cost(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
    days: int = 30,
):
    """Get cost breakdown for the last N days.

    Returns daily cost breakdown showing spending trend over time.
    Useful for budgeting and usage analysis.
    """
    from datetime import timedelta

    try:
        start_date = (datetime.now() - timedelta(days=days)).date()

        response = supabase.table("agent_runs").select(
            "started_at, model_cost_usd"
        ).eq("tenant_id", tenant.tenant_id).gte(
            "started_at", start_date.isoformat()
        ).execute()

        runs = response.data

        # Aggregate by day
        daily_costs = {}
        for run in runs:
            date_str = run["started_at"].split("T")[0]
            daily_costs[date_str] = daily_costs.get(date_str, 0) + run["model_cost_usd"]

        total_cost = sum(daily_costs.values())
        avg_cost = total_cost / len(daily_costs) if daily_costs else 0

        return CostBreakdown(
            period_days=days,
            total_cost_usd=total_cost,
            daily_costs=daily_costs,
            average_daily_cost=avg_cost,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/billing", response_model=BillingInfo)
async def get_billing_info(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
):
    """Get billing information and budget status.

    Returns current spending vs budget, usage percentage,
    and recommended actions if budget is running low.
    """
    from datetime import timedelta

    try:
        today = date.today()
        first_day = today.replace(day=1).isoformat()

        # Get tenant settings
        tenant_response = supabase.table("tenants").select("settings").eq(
            "id", tenant.tenant_id
        ).single().execute()

        settings_data = tenant_response.data.get("settings", {})
        monthly_budget = settings_data.get("monthly_budget_usd", 500.0)

        # Get current spending
        try:
            usage_response = supabase.table("usage_metrics").select(
                "total_cost_usd"
            ).eq("tenant_id", tenant.tenant_id).eq(
                "billing_period", first_day
            ).single().execute()

            current_spending = usage_response.data["total_cost_usd"]
        except Exception:
            current_spending = 0.0

        remaining = monthly_budget - current_spending
        usage_percentage = (current_spending / monthly_budget * 100) if monthly_budget > 0 else 0

        return BillingInfo(
            tenant_id=tenant.tenant_id,
            monthly_budget_usd=monthly_budget,
            current_spending_usd=current_spending,
            remaining_budget_usd=max(0, remaining),
            usage_percentage=usage_percentage,
            billing_period=first_day,
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/tokens")
async def get_token_usage(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
    days: int = 30,
):
    """Get token consumption breakdown.

    Returns input tokens, output tokens, and total consumption
    over the specified period.
    """
    from datetime import timedelta

    try:
        start_date = (datetime.now() - timedelta(days=days)).date()

        response = supabase.table("agent_runs").select(
            "input_tokens, output_tokens, started_at"
        ).eq("tenant_id", tenant.tenant_id).gte(
            "started_at", start_date.isoformat()
        ).execute()

        runs = response.data

        total_input = sum(r["input_tokens"] for r in runs)
        total_output = sum(r["output_tokens"] for r in runs)
        total = total_input + total_output

        # Daily breakdown
        daily_tokens = {}
        for run in runs:
            date_str = run["started_at"].split("T")[0]
            if date_str not in daily_tokens:
                daily_tokens[date_str] = {"input": 0, "output": 0}
            daily_tokens[date_str]["input"] += run["input_tokens"]
            daily_tokens[date_str]["output"] += run["output_tokens"]

        return {
            "period_days": days,
            "total_tokens": total,
            "input_tokens": total_input,
            "output_tokens": total_output,
            "average_tokens_per_run": total / len(runs) if runs else 0,
            "daily_breakdown": daily_tokens,
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )

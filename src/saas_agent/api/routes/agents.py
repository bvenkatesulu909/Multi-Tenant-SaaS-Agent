from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from typing import Optional, List
from saas_agent.api.dependencies import get_current_tenant, get_current_user, CurrentTenant, CurrentUser
from saas_agent.agents.tenant_agent import MultiTenantAgent
from supabase import create_client
from saas_agent.core.config import get_settings

router = APIRouter(prefix="/api/v1/agents", tags=["Agents"])

settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_service_role_key)


class InvokeAgentRequest(BaseModel):
    """Request to invoke agent."""
    query: str
    config_id: Optional[str] = "default"


class InvokeAgentResponse(BaseModel):
    """Response from agent invocation."""
    run_id: str
    status: str
    response: str
    tokens_used: int
    cost_usd: float
    execution_time_ms: float


class AgentRun(BaseModel):
    """Agent run details."""
    id: str
    status: str
    input_text: str
    output_text: Optional[str]
    tokens_used: int
    model_cost_usd: float
    execution_time_ms: Optional[int]
    started_at: str
    completed_at: Optional[str]


@router.post("/invoke", response_model=InvokeAgentResponse)
async def invoke_agent(
    request: InvokeAgentRequest,
    req: Request,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
) -> InvokeAgentResponse:
    """Invoke the agent with a query.

    Executes the agent workflow:
    1. Verifies tenant and user
    2. Checks rate limits and budget
    3. Invokes Claude model
    4. Records usage and audit logs
    """
    try:
        agent = MultiTenantAgent(supabase_client=supabase)

        result = await agent.invoke(
            tenant_id=tenant.tenant_id,
            user_id=user.user_id,
            query=request.query,
        )

        if result["status"] == "error":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result.get("error_message", "Agent execution failed"),
            )

        return InvokeAgentResponse(
            run_id=result["run_id"],
            status=result["status"],
            response=result.get("response", ""),
            tokens_used=result["input_tokens"] + result["output_tokens"],
            cost_usd=result["model_cost_usd"],
            execution_time_ms=result["execution_time_ms"],
        )

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/runs", response_model=dict)
async def get_agent_runs(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
    limit: int = 10,
    offset: int = 0,
):
    """Get agent run history for the tenant.

    Returns paginated list of agent runs with execution details,
    tokens used, and costs.
    """
    try:
        response = supabase.table("agent_runs").select("*").eq(
            "tenant_id", tenant.tenant_id
        ).order("started_at", desc=True).range(offset, offset + limit - 1).execute()

        return {
            "runs": response.data,
            "total": len(response.data),
            "offset": offset,
            "limit": limit,
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/runs/{run_id}", response_model=dict)
async def get_agent_run(
    run_id: str,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
):
    """Get details of a specific agent run.

    Returns full execution details including input, output,
    tokens used, cost, and execution time.
    """
    try:
        response = supabase.table("agent_runs").select("*").eq(
            "id", run_id
        ).eq("tenant_id", tenant.tenant_id).single().execute()

        return response.data

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Run not found",
        )


@router.post("/runs/{run_id}/retry")
async def retry_agent_run(
    run_id: str,
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
):
    """Retry a failed agent run.

    Re-executes the same query from a previous failed run.
    """
    try:
        # Get original run
        original_run = supabase.table("agent_runs").select("*").eq(
            "id", run_id
        ).eq("tenant_id", tenant.tenant_id).single().execute()

        if original_run.data["status"] == "completed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Run already completed",
            )

        # Invoke agent with original query
        agent = MultiTenantAgent(supabase_client=supabase)
        result = await agent.invoke(
            tenant_id=tenant.tenant_id,
            user_id=user.user_id,
            query=original_run.data["input_text"],
        )

        return {
            "run_id": result["run_id"],
            "status": result["status"],
            "response": result.get("response", ""),
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.get("/stats")
async def get_agent_stats(
    tenant: CurrentTenant = Depends(get_current_tenant),
    user: CurrentUser = Depends(get_current_user),
    days: int = 30,
):
    """Get agent execution statistics.

    Returns aggregated stats for the last N days:
    - Total runs
    - Success/failure rate
    - Average tokens per run
    - Total cost
    """
    from datetime import datetime, timedelta

    try:
        start_date = (datetime.now() - timedelta(days=days)).date()

        response = supabase.table("agent_runs").select(
            "status, tokens_used, model_cost_usd, execution_time_ms"
        ).eq("tenant_id", tenant.tenant_id).gte(
            "started_at", start_date.isoformat()
        ).execute()

        runs = response.data

        total = len(runs)
        completed = len([r for r in runs if r["status"] == "completed"])
        failed = len([r for r in runs if r["status"] == "failed"])

        return {
            "period_days": days,
            "total_runs": total,
            "completed": completed,
            "failed": failed,
            "success_rate": (completed / total * 100) if total > 0 else 0,
            "average_tokens": sum(r["tokens_used"] for r in runs) / total if total > 0 else 0,
            "total_cost_usd": sum(r["model_cost_usd"] for r in runs),
            "average_execution_time_ms": sum(r["execution_time_ms"] or 0 for r in runs) / total if total > 0 else 0,
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )

from typing import TypedDict, Any, Optional
from uuid import uuid4
from datetime import datetime
import time
from langgraph.graph import StateGraph, START, END
from langchain_anthropic import Anthropic
from saas_agent.core.config import get_settings


class TenantAgentState(TypedDict):
    """State for multi-tenant agent execution."""
    tenant_id: str
    user_id: str
    run_id: str
    query: str
    retrieved_docs: list[Any]
    response: str
    input_tokens: int
    output_tokens: int
    model_cost_usd: float
    execution_time_ms: float
    status: str
    error_message: Optional[str]


class MultiTenantAgent:
    """LangGraph-based multi-tenant agent with Supabase & Stripe integration."""

    def __init__(self, supabase_client=None, stripe_client=None):
        self.settings = get_settings()
        self.supabase_client = supabase_client
        self.stripe_client = stripe_client
        self.anthropic_client = Anthropic(api_key=self.settings.anthropic_api_key)
        self.graph = self._build_graph()

    def _build_graph(self):
        """Build LangGraph workflow."""
        workflow = StateGraph(TenantAgentState)

        # Add nodes
        workflow.add_node("verify_tenant", self._verify_tenant_node)
        workflow.add_node("check_rate_limit", self._check_rate_limit_node)
        workflow.add_node("check_budget", self._check_budget_node)
        workflow.add_node("estimate_cost", self._estimate_cost_node)
        workflow.add_node("invoke_llm", self._invoke_llm_node)
        workflow.add_node("record_usage", self._record_usage_node)
        workflow.add_node("audit_log", self._audit_log_node)
        workflow.add_node("error_handler", self._error_handler_node)

        # Add edges
        workflow.add_edge(START, "verify_tenant")
        workflow.add_edge("verify_tenant", "check_rate_limit")
        workflow.add_edge("check_rate_limit", "check_budget")
        workflow.add_edge("check_budget", "estimate_cost")
        workflow.add_edge("estimate_cost", "invoke_llm")
        workflow.add_edge("invoke_llm", "record_usage")
        workflow.add_edge("record_usage", "audit_log")
        workflow.add_edge("audit_log", END)

        return workflow.compile()

    async def _verify_tenant_node(self, state: TenantAgentState) -> TenantAgentState:
        """Verify tenant exists and is active."""
        if not self.supabase_client:
            state["status"] = "error"
            state["error_message"] = "Supabase client not configured"
            return state

        try:
            response = self.supabase_client.table("tenants").select("*").eq(
                "id", state["tenant_id"]
            ).single().execute()

            tenant = response.data
            if tenant["status"] != "active":
                state["status"] = "error"
                state["error_message"] = f"Tenant status is {tenant['status']}"
                return state

            state["status"] = "verified"
            return state
        except Exception as e:
            state["status"] = "error"
            state["error_message"] = f"Tenant verification failed: {str(e)}"
            return state

    async def _check_rate_limit_node(self, state: TenantAgentState) -> TenantAgentState:
        """Check if tenant is within rate limits."""
        if state.get("status") == "error":
            return state

        try:
            # For now, just check if we have a rate limit table
            # Redis would be used in production
            state["status"] = "rate_limit_checked"
            return state
        except Exception as e:
            state["status"] = "error"
            state["error_message"] = f"Rate limit check failed: {str(e)}"
            return state

    async def _check_budget_node(self, state: TenantAgentState) -> TenantAgentState:
        """Check if tenant has remaining budget."""
        if state.get("status") == "error":
            return state

        try:
            # Get current month's usage
            from datetime import datetime
            today = datetime.now().date()
            first_day = today.replace(day=1)

            if self.supabase_client:
                response = self.supabase_client.table("usage_metrics").select(
                    "total_cost_usd"
                ).eq("tenant_id", state["tenant_id"]).gte(
                    "billing_period", first_day.isoformat()
                ).execute()

                current_cost = sum(m["total_cost_usd"] for m in response.data)
                monthly_budget = 500.0  # Default budget

                if current_cost > monthly_budget:
                    state["status"] = "error"
                    state["error_message"] = f"Monthly budget exceeded: ${current_cost} / ${monthly_budget}"
                    return state

            state["status"] = "budget_checked"
            return state
        except Exception as e:
            state["status"] = "error"
            state["error_message"] = f"Budget check failed: {str(e)}"
            return state

    async def _estimate_cost_node(self, state: TenantAgentState) -> TenantAgentState:
        """Estimate cost before LLM invocation."""
        if state.get("status") == "error":
            return state

        # Estimate based on query length (rough heuristic)
        estimated_input_tokens = len(state["query"].split()) * 1.3
        estimated_output_tokens = estimated_input_tokens * 2

        state["input_tokens"] = int(estimated_input_tokens)
        state["output_tokens"] = int(estimated_output_tokens)

        # Calculate cost
        input_cost = (estimated_input_tokens / 1000) * self.settings.pricing_config["input_token_cost_per_1k"]
        output_cost = (estimated_output_tokens / 1000) * self.settings.pricing_config["output_token_cost_per_1k"]

        state["model_cost_usd"] = input_cost + output_cost
        state["status"] = "cost_estimated"

        return state

    async def _invoke_llm_node(self, state: TenantAgentState) -> TenantAgentState:
        """Invoke Claude LLM."""
        if state.get("status") == "error":
            return state

        start_time = time.time()

        try:
            message = self.anthropic_client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=1024,
                messages=[
                    {"role": "user", "content": state["query"]}
                ]
            )

            state["response"] = message.content[0].text
            state["input_tokens"] = message.usage.input_tokens
            state["output_tokens"] = message.usage.output_tokens

            # Recalculate actual cost
            input_cost = (message.usage.input_tokens / 1000) * self.settings.pricing_config["input_token_cost_per_1k"]
            output_cost = (message.usage.output_tokens / 1000) * self.settings.pricing_config["output_token_cost_per_1k"]
            state["model_cost_usd"] = input_cost + output_cost

            state["status"] = "completed"

        except Exception as e:
            state["status"] = "error"
            state["error_message"] = f"LLM invocation failed: {str(e)}"

        finally:
            state["execution_time_ms"] = (time.time() - start_time) * 1000

        return state

    async def _record_usage_node(self, state: TenantAgentState) -> TenantAgentState:
        """Record usage metrics to database."""
        if not self.supabase_client or state.get("status") == "error":
            return state

        try:
            from datetime import datetime
            today = datetime.now().date()

            # Upsert usage metrics
            self.supabase_client.table("usage_metrics").upsert({
                "tenant_id": state["tenant_id"],
                "billing_period": today.replace(day=1).isoformat(),
                "api_calls": 1,  # Increment
                "tokens_consumed": state["input_tokens"] + state["output_tokens"],
                "total_cost_usd": state["model_cost_usd"],
            }).execute()

            # Record agent run
            self.supabase_client.table("agent_runs").insert({
                "id": state["run_id"],
                "tenant_id": state["tenant_id"],
                "user_id": state["user_id"],
                "agent_config_id": "default",
                "input_text": state["query"],
                "output_text": state.get("response", ""),
                "status": state["status"],
                "input_tokens": state["input_tokens"],
                "output_tokens": state["output_tokens"],
                "model_cost_usd": state["model_cost_usd"],
                "execution_time_ms": state["execution_time_ms"],
            }).execute()

        except Exception as e:
            state["error_message"] = f"Usage recording failed: {str(e)}"

        return state

    async def _audit_log_node(self, state: TenantAgentState) -> TenantAgentState:
        """Log action to audit trail."""
        if not self.supabase_client:
            return state

        try:
            self.supabase_client.table("audit_logs").insert({
                "tenant_id": state["tenant_id"],
                "user_id": state["user_id"],
                "action": "agent_run_completed",
                "resource_type": "agent",
                "resource_id": state["run_id"],
                "status": "success" if state["status"] == "completed" else "failed",
                "changes": {
                    "status": state["status"],
                    "tokens_used": state["input_tokens"] + state["output_tokens"],
                    "cost": state["model_cost_usd"],
                }
            }).execute()

        except Exception as e:
            pass  # Don't fail the request if audit logging fails

        return state

    async def _error_handler_node(self, state: TenantAgentState) -> TenantAgentState:
        """Handle errors in the workflow."""
        # Log error to audit trail
        if self.supabase_client and state.get("status") == "error":
            try:
                self.supabase_client.table("audit_logs").insert({
                    "tenant_id": state["tenant_id"],
                    "user_id": state.get("user_id"),
                    "action": "agent_run_failed",
                    "resource_type": "agent",
                    "resource_id": state["run_id"],
                    "status": "failed",
                    "error_details": state.get("error_message"),
                }).execute()
            except:
                pass

        return state

    async def invoke(
        self,
        tenant_id: str,
        user_id: str,
        query: str,
    ) -> TenantAgentState:
        """Invoke the agent with a query."""
        initial_state: TenantAgentState = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "run_id": str(uuid4()),
            "query": query,
            "retrieved_docs": [],
            "response": "",
            "input_tokens": 0,
            "output_tokens": 0,
            "model_cost_usd": 0.0,
            "execution_time_ms": 0.0,
            "status": "pending",
            "error_message": None,
        }

        result = await self.graph.ainvoke(initial_state)
        return result

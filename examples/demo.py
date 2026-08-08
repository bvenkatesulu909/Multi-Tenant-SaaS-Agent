#!/usr/bin/env python
"""Demo script showing how to use the Multi-Tenant SaaS Agent API.

This script demonstrates:
1. Generating JWT tokens
2. Invoking the agent
3. Checking usage metrics
4. Viewing billing information
5. Accessing audit logs
"""

import requests
import json
from datetime import datetime
from uuid import uuid4
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.saas_agent.auth.jwt import JWTManager
from src.saas_agent.core.config import get_settings


class SaaSAgentDemo:
    """Demo client for the SaaS Agent API."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.jwt_manager = JWTManager()
        self.tenant_id = str(uuid4())
        self.user_id = str(uuid4())
        self.token = self._generate_token()

    def _generate_token(self) -> str:
        """Generate JWT token for authenticated requests."""
        token = self.jwt_manager.create_token(
            user_id=self.user_id,
            tenant_id=self.tenant_id,
            email="demo@example.com",
            role="admin",
        )
        return token

    def _get_headers(self) -> dict:
        """Get authorization headers."""
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def health_check(self) -> dict:
        """Check API health."""
        print("\n📋 Health Check")
        print("=" * 50)

        response = requests.get(f"{self.base_url}/health")
        data = response.json()

        print(f"Status: {response.status_code}")
        print(f"Service: {data.get('service')}")
        print(f"Version: {data.get('version')}")

        return data

    def invoke_agent(self, query: str) -> dict:
        """Invoke the agent with a query."""
        print(f"\n🤖 Invoking Agent")
        print("=" * 50)
        print(f"Query: {query}")

        payload = {"query": query}
        response = requests.post(
            f"{self.base_url}/api/v1/agents/invoke",
            headers=self._get_headers(),
            json=payload,
        )

        if response.status_code == 200:
            data = response.json()
            print(f"Run ID: {data.get('run_id')}")
            print(f"Status: {data.get('status')}")
            print(f"Response: {data.get('response')[:100]}...")
            print(f"Tokens Used: {data.get('tokens_used')}")
            print(f"Cost: ${data.get('cost_usd'):.4f}")
            print(f"Execution Time: {data.get('execution_time_ms'):.1f}ms")
            return data
        else:
            print(f"Error: {response.status_code}")
            print(response.json())
            return {}

    def get_agent_runs(self, limit: int = 5) -> list:
        """Get agent run history."""
        print(f"\n📜 Agent Run History")
        print("=" * 50)

        response = requests.get(
            f"{self.base_url}/api/v1/agents/runs",
            headers=self._get_headers(),
            params={"limit": limit},
        )

        if response.status_code == 200:
            data = response.json()
            runs = data.get("runs", [])
            print(f"Total Runs: {data.get('total')}")

            for i, run in enumerate(runs[:3], 1):
                print(f"\n  Run {i}:")
                print(f"    ID: {run.get('id')}")
                print(f"    Status: {run.get('status')}")
                print(f"    Cost: ${run.get('model_cost_usd'):.4f}")
                print(f"    Tokens: {run.get('tokens_used')}")

            return runs
        else:
            print(f"Error: {response.status_code}")
            return []

    def get_usage_metrics(self) -> dict:
        """Get current month's usage metrics."""
        print(f"\n📊 Usage Metrics (Current Month)")
        print("=" * 50)

        response = requests.get(
            f"{self.base_url}/api/v1/usage/metrics",
            headers=self._get_headers(),
        )

        if response.status_code == 200:
            data = response.json()
            print(f"Billing Period: {data.get('billing_period')}")
            print(f"API Calls: {data.get('api_calls')}")
            print(f"Tokens Consumed: {data.get('tokens_consumed'):,}")
            print(f"Total Cost: ${data.get('total_cost_usd'):.2f}")
            return data
        else:
            print(f"Error: {response.status_code}")
            return {}

    def get_usage_cost(self, days: int = 7) -> dict:
        """Get cost breakdown for recent period."""
        print(f"\n💰 Cost Breakdown (Last {days} Days)")
        print("=" * 50)

        response = requests.get(
            f"{self.base_url}/api/v1/usage/cost",
            headers=self._get_headers(),
            params={"days": days},
        )

        if response.status_code == 200:
            data = response.json()
            print(f"Total Cost: ${data.get('total_cost_usd'):.2f}")
            print(f"Average Daily: ${data.get('average_daily_cost'):.2f}")

            daily_costs = data.get("daily_costs", {})
            if daily_costs:
                print("\n  Daily Breakdown:")
                for date in sorted(daily_costs.keys())[-5:]:
                    cost = daily_costs[date]
                    print(f"    {date}: ${cost:.2f}")

            return data
        else:
            print(f"Error: {response.status_code}")
            return {}

    def get_billing_info(self) -> dict:
        """Get billing information."""
        print(f"\n💳 Billing Information")
        print("=" * 50)

        response = requests.get(
            f"{self.base_url}/api/v1/usage/billing",
            headers=self._get_headers(),
        )

        if response.status_code == 200:
            data = response.json()
            budget = data.get("monthly_budget_usd")
            spending = data.get("current_spending_usd")
            usage_pct = data.get("usage_percentage")

            print(f"Monthly Budget: ${budget:.2f}")
            print(f"Current Spending: ${spending:.2f}")
            print(f"Remaining: ${data.get('remaining_budget_usd'):.2f}")
            print(f"Usage: {usage_pct:.1f}%")

            # Draw progress bar
            bar_length = 30
            filled = int(bar_length * usage_pct / 100)
            bar = "█" * filled + "░" * (bar_length - filled)
            print(f"  [{bar}] {usage_pct:.0f}%")

            return data
        else:
            print(f"Error: {response.status_code}")
            return {}

    def get_audit_logs(self, limit: int = 10) -> list:
        """Get audit logs."""
        print(f"\n🔍 Audit Logs (Last {limit})")
        print("=" * 50)

        response = requests.get(
            f"{self.base_url}/api/v1/admin/audit-logs",
            headers=self._get_headers(),
            params={"limit": limit},
        )

        if response.status_code == 200:
            data = response.json()
            logs = data.get("logs", [])

            print(f"Total: {data.get('total')}")

            for i, log in enumerate(logs[:5], 1):
                print(f"\n  Log {i}:")
                print(f"    Action: {log.get('action')}")
                print(f"    Resource: {log.get('resource_type')}")
                print(f"    Status: {log.get('status')}")
                print(f"    Time: {log.get('created_at')}")

            return logs
        else:
            print(f"Error: {response.status_code}")
            return []

    def run_demo(self):
        """Run full demo."""
        print("\n" + "=" * 50)
        print("🚀 Multi-Tenant SaaS Agent Demo")
        print("=" * 50)

        print(f"\nTenant ID: {self.tenant_id}")
        print(f"User ID: {self.user_id}")

        # 1. Health check
        self.health_check()

        # 2. Invoke agent
        result = self.invoke_agent("What is the capital of France?")

        # 3. Get run history
        self.get_agent_runs()

        # 4. Get usage metrics
        self.get_usage_metrics()

        # 5. Get cost breakdown
        self.get_usage_cost()

        # 6. Get billing info
        self.get_billing_info()

        # 7. Get audit logs
        self.get_audit_logs()

        print("\n" + "=" * 50)
        print("✅ Demo Complete!")
        print("=" * 50 + "\n")


def main():
    """Run the demo."""
    demo = SaaSAgentDemo()
    demo.run_demo()


if __name__ == "__main__":
    main()

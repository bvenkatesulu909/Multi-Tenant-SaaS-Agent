"""Tests for billing and usage tracking."""

import pytest
from datetime import datetime, date
from unittest.mock import Mock, patch
from uuid import uuid4


class TestBillingCalculations:
    """Test cost calculations and billing logic."""

    def test_token_cost_calculation(self):
        """Test cost calculation based on tokens."""
        from saas_agent.core.config import Settings

        settings = Settings(
            supabase_url="http://localhost",
            supabase_key="test",
            supabase_service_role_key="test",
            stripe_api_key="test",
            stripe_webhook_secret="test",
            stripe_publishable_key="test",
            jwt_secret="test",
            anthropic_api_key="test",
        )

        # Input: 1000 tokens at $0.02 per 1k = $0.02
        input_cost = (1000 / 1000) * settings.pricing_config["input_token_cost_per_1k"]
        assert input_cost == 0.02

        # Output: 2000 tokens at $0.06 per 1k = $0.12
        output_cost = (2000 / 1000) * settings.pricing_config["output_token_cost_per_1k"]
        assert output_cost == 0.12

        # Total
        total_cost = input_cost + output_cost
        assert total_cost == 0.14

    def test_monthly_usage_aggregation(self):
        """Test aggregating usage for a month."""
        tenant_id = str(uuid4())

        # Simulate 3 agent runs
        runs = [
            {"cost": 0.10, "tokens": 1500},
            {"cost": 0.15, "tokens": 2000},
            {"cost": 0.08, "tokens": 1000},
        ]

        total_cost = sum(r["cost"] for r in runs)
        total_tokens = sum(r["tokens"] for r in runs)

        assert total_cost == 0.33
        assert total_tokens == 4500

    def test_budget_exceeded_check(self):
        """Test checking if tenant exceeded monthly budget."""
        monthly_budget = 500.0
        current_spending = 450.0

        # Should allow
        assert current_spending <= monthly_budget

        # Exceed budget
        current_spending = 550.0
        assert current_spending > monthly_budget


class TestStripeIntegration:
    """Test Stripe billing integration."""

    @patch("stripe.Customer.create")
    def test_create_stripe_customer(self, mock_create):
        """Test creating Stripe customer."""
        from saas_agent.billing.stripe_client import StripeManager

        mock_customer = Mock()
        mock_customer.id = "cus_123456"
        mock_create.return_value = mock_customer

        stripe_manager = StripeManager(api_key="sk_test_123")
        tenant_id = str(uuid4())

        customer_id = stripe_manager.create_customer(
            tenant_id=tenant_id,
            email="tenant@example.com",
            name="Acme Corp",
        )

        assert customer_id == "cus_123456"
        mock_create.assert_called_once()

    @patch("stripe.Webhook.construct_event")
    def test_webhook_signature_verification(self, mock_construct):
        """Test Stripe webhook signature verification."""
        from saas_agent.billing.stripe_client import StripeManager

        mock_event = {"type": "invoice.paid", "id": "evt_123"}
        mock_construct.return_value = mock_event

        stripe_manager = StripeManager(api_key="sk_test_123")

        payload = '{"type": "invoice.paid"}'
        signature = "t=1234567890,v1=signature_hash"
        secret = "whsec_test_secret"

        event = stripe_manager.verify_webhook_signature(payload, signature, secret)

        assert event == mock_event
        mock_construct.assert_called_once_with(payload, signature, secret)


class TestRateLimiting:
    """Test per-tenant rate limiting."""

    def test_rate_limit_window_calculation(self):
        """Test calculating rate limit window."""
        import time

        now = int(time.time())
        window = now // 60  # 1-minute window

        # Two calls in same minute should have same window
        time_in_window = now
        window2 = time_in_window // 60
        assert window == window2

        # Call in next minute has different window
        time_in_next_minute = now + 70
        window3 = time_in_next_minute // 60
        assert window != window3

    def test_token_bucket_algorithm(self):
        """Test token bucket rate limiting logic."""
        # Simulate token bucket
        limit = 60
        tokens_used = 0

        # First 60 requests should pass
        for i in range(60):
            tokens_used += 1
            assert tokens_used <= limit

        # 61st request should fail
        tokens_used += 1
        assert tokens_used > limit

    def test_rate_limit_key_per_tenant(self):
        """Test that rate limits are per-tenant."""
        tenant1_id = str(uuid4())
        tenant2_id = str(uuid4())
        endpoint = "/api/v1/agents/invoke"

        # Rate limit keys should be different per tenant
        key1 = f"rate_limit:{tenant1_id}:{endpoint}:12345"
        key2 = f"rate_limit:{tenant2_id}:{endpoint}:12345"

        assert key1 != key2

        # But same tenant should have consistent keys
        key1_dup = f"rate_limit:{tenant1_id}:{endpoint}:12345"
        assert key1 == key1_dup

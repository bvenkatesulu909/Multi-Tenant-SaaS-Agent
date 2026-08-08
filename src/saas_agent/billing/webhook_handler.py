from typing import Optional, Dict, Any
from datetime import datetime
from saas_agent.billing.stripe_client import StripeManager


class StripeWebhookHandler:
    """Handle Stripe webhook events for billing and subscription management."""

    def __init__(self, supabase_client=None):
        self.supabase = supabase_client
        self.stripe_manager = StripeManager()

    async def handle_webhook(self, event: Dict[str, Any]) -> bool:
        """Route webhook events to appropriate handlers."""
        event_type = event.get("type")
        event_data = event.get("data", {}).get("object", {})

        if event_type == "invoice.paid":
            return await self._handle_invoice_paid(event_data, event)
        elif event_type == "invoice.payment_failed":
            return await self._handle_invoice_payment_failed(event_data, event)
        elif event_type == "customer.subscription.created":
            return await self._handle_subscription_created(event_data, event)
        elif event_type == "customer.subscription.deleted":
            return await self._handle_subscription_deleted(event_data, event)
        elif event_type == "customer.subscription.updated":
            return await self._handle_subscription_updated(event_data, event)

        return True  # Accept event even if we don't handle it

    async def _handle_invoice_paid(
        self, invoice: Dict[str, Any], event: Dict[str, Any]
    ) -> bool:
        """Handle paid invoice."""
        if not self.supabase:
            return True

        try:
            customer_id = invoice.get("customer")
            amount_paid = invoice.get("amount_paid") / 100  # Convert from cents

            # Get tenant by Stripe customer ID
            response = self.supabase.table("tenants").select("*").eq(
                "stripe_customer_id", customer_id
            ).single().execute()

            tenant = response.data

            # Record billing event
            self.supabase.table("billing_events").insert({
                "tenant_id": tenant["id"],
                "event_type": "payment_succeeded",
                "stripe_event_id": event.get("id"),
                "amount_usd": amount_paid,
                "metadata": {
                    "invoice_id": invoice.get("id"),
                    "status": invoice.get("status"),
                }
            }).execute()

            # Update tenant status if suspended
            if tenant["status"] == "suspended":
                self.supabase.table("tenants").update({
                    "status": "active"
                }).eq("id", tenant["id"]).execute()

            return True

        except Exception as e:
            print(f"Error handling invoice.paid: {str(e)}")
            return False

    async def _handle_invoice_payment_failed(
        self, invoice: Dict[str, Any], event: Dict[str, Any]
    ) -> bool:
        """Handle failed payment."""
        if not self.supabase:
            return True

        try:
            customer_id = invoice.get("customer")
            amount_due = invoice.get("amount_due") / 100

            # Get tenant
            response = self.supabase.table("tenants").select("*").eq(
                "stripe_customer_id", customer_id
            ).single().execute()

            tenant = response.data

            # Record billing event
            self.supabase.table("billing_events").insert({
                "tenant_id": tenant["id"],
                "event_type": "payment_failed",
                "stripe_event_id": event.get("id"),
                "amount_usd": amount_due,
                "metadata": {
                    "invoice_id": invoice.get("id"),
                    "next_payment_attempt": invoice.get("next_payment_attempt"),
                }
            }).execute()

            # Check if this is a recurring failure
            failed_count = self.supabase.table("billing_events").select("*").eq(
                "tenant_id", tenant["id"]
            ).eq("event_type", "payment_failed").execute()

            if len(failed_count.data) >= 3:
                # Suspend tenant after 3 failed payments
                self.supabase.table("tenants").update({
                    "status": "suspended"
                }).eq("id", tenant["id"]).execute()

            return True

        except Exception as e:
            print(f"Error handling invoice.payment_failed: {str(e)}")
            return False

    async def _handle_subscription_created(
        self, subscription: Dict[str, Any], event: Dict[str, Any]
    ) -> bool:
        """Handle new subscription."""
        if not self.supabase:
            return True

        try:
            customer_id = subscription.get("customer")

            # Get tenant
            response = self.supabase.table("tenants").select("*").eq(
                "stripe_customer_id", customer_id
            ).single().execute()

            tenant = response.data

            # Update subscription ID
            self.supabase.table("tenants").update({
                "stripe_subscription_id": subscription.get("id"),
                "status": "active",
            }).eq("id", tenant["id"]).execute()

            # Record billing event
            self.supabase.table("billing_events").insert({
                "tenant_id": tenant["id"],
                "event_type": "subscription_created",
                "stripe_event_id": event.get("id"),
                "metadata": {
                    "subscription_id": subscription.get("id"),
                    "plan": subscription.get("items").get("data")[0].get("price").get("id"),
                }
            }).execute()

            return True

        except Exception as e:
            print(f"Error handling subscription.created: {str(e)}")
            return False

    async def _handle_subscription_deleted(
        self, subscription: Dict[str, Any], event: Dict[str, Any]
    ) -> bool:
        """Handle subscription cancellation."""
        if not self.supabase:
            return True

        try:
            customer_id = subscription.get("customer")

            # Get tenant
            response = self.supabase.table("tenants").select("*").eq(
                "stripe_customer_id", customer_id
            ).single().execute()

            tenant = response.data

            # Update tenant status
            self.supabase.table("tenants").update({
                "stripe_subscription_id": None,
                "status": "cancelled",
            }).eq("id", tenant["id"]).execute()

            # Record billing event
            self.supabase.table("billing_events").insert({
                "tenant_id": tenant["id"],
                "event_type": "subscription_cancelled",
                "stripe_event_id": event.get("id"),
            }).execute()

            return True

        except Exception as e:
            print(f"Error handling subscription.deleted: {str(e)}")
            return False

    async def _handle_subscription_updated(
        self, subscription: Dict[str, Any], event: Dict[str, Any]
    ) -> bool:
        """Handle subscription update."""
        if not self.supabase:
            return True

        try:
            customer_id = subscription.get("customer")

            # Get tenant
            response = self.supabase.table("tenants").select("*").eq(
                "stripe_customer_id", customer_id
            ).single().execute()

            tenant = response.data

            # Record billing event
            self.supabase.table("billing_events").insert({
                "tenant_id": tenant["id"],
                "event_type": "subscription_updated",
                "stripe_event_id": event.get("id"),
                "metadata": {
                    "subscription_id": subscription.get("id"),
                    "status": subscription.get("status"),
                }
            }).execute()

            return True

        except Exception as e:
            print(f"Error handling subscription.updated: {str(e)}")
            return False

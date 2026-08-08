import stripe
from typing import Optional, Dict, Any
from saas_agent.core.config import get_settings


class StripeManager:
    """Wrapper around Stripe API for multi-tenant billing."""

    def __init__(self, api_key: str = None):
        self.api_key = api_key or get_settings().stripe_api_key
        stripe.api_key = self.api_key

    def create_customer(self, tenant_id: str, email: str, name: str) -> str:
        """Create a new Stripe customer for a tenant."""
        customer = stripe.Customer.create(
            email=email,
            name=name,
            metadata={"tenant_id": tenant_id}
        )
        return customer.id

    def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        tenant_id: str
    ) -> str:
        """Create a subscription for a customer."""
        subscription = stripe.Subscription.create(
            customer=customer_id,
            items=[{"price": price_id}],
            metadata={"tenant_id": tenant_id},
            off_session=True,
        )
        return subscription.id

    def submit_usage_metric(
        self,
        customer_id: str,
        metric_name: str,
        quantity: int,
        timestamp: int,
    ) -> str:
        """Submit usage metric for billing.meter_event."""
        try:
            event = stripe.billing.MeterEvent.create(
                event_name=metric_name,
                customer=customer_id,
                value=quantity,
                timestamp=timestamp,
            )
            return event.id
        except stripe.error.StripeError as e:
            raise Exception(f"Failed to submit meter event: {str(e)}")

    def get_customer_by_id(self, customer_id: str) -> Dict[str, Any]:
        """Retrieve customer details."""
        return stripe.Customer.retrieve(customer_id)

    def list_subscriptions(self, customer_id: str) -> list:
        """List subscriptions for a customer."""
        subscriptions = stripe.Subscription.list(customer=customer_id)
        return subscriptions.data

    def cancel_subscription(self, subscription_id: str) -> str:
        """Cancel a subscription."""
        subscription = stripe.Subscription.delete(subscription_id)
        return subscription.status

    def create_invoice(
        self,
        customer_id: str,
        description: str,
        amount_cents: int,
    ) -> str:
        """Create an invoice for a customer."""
        invoice = stripe.Invoice.create(
            customer=customer_id,
            collection_method="send_invoice",
            due_date=None,
        )

        # Add line item
        stripe.InvoiceItem.create(
            invoice=invoice.id,
            customer=customer_id,
            amount=amount_cents,
            currency="usd",
            description=description,
        )

        # Finalize invoice
        invoice = stripe.Invoice.finalize_invoice(invoice.id)
        return invoice.id

    def get_invoice(self, invoice_id: str) -> Dict[str, Any]:
        """Retrieve invoice details."""
        return stripe.Invoice.retrieve(invoice_id)

    def verify_webhook_signature(
        self,
        payload: str,
        signature: str,
        endpoint_secret: str,
    ) -> Optional[Dict[str, Any]]:
        """Verify and parse webhook payload."""
        try:
            event = stripe.Webhook.construct_event(
                payload, signature, endpoint_secret
            )
            return event
        except stripe.error.SignatureVerificationError:
            return None

    def refund_charge(self, charge_id: str, amount: Optional[int] = None) -> str:
        """Refund a charge."""
        refund = stripe.Refund.create(
            charge=charge_id,
            amount=amount,
        )
        return refund.id

    def list_customers_by_metadata(self, key: str, value: str) -> list:
        """List customers by metadata."""
        customers = stripe.Customer.list(limit=100)
        matching = [c for c in customers.data if c.metadata.get(key) == value]
        return matching

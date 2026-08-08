"""Multi-Tenant SaaS Agent with Supabase, Stripe, and LangGraph."""

__version__ = "0.1.0"
__author__ = "Your Name"
__description__ = "Production-ready multi-tenant SaaS agent platform"

from saas_agent.core.config import get_settings

__all__ = ["get_settings"]

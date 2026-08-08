from fastapi import FastAPI, Request, HTTPException, status
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from saas_agent.core.config import get_settings
from saas_agent.api.middleware import (
    TenantContextMiddleware,
    RateLimitMiddleware,
    AuditLoggingMiddleware,
    ErrorHandlingMiddleware,
)
from saas_agent.api.routes import agents_router, usage_router, admin_router
from supabase import create_client


# Initialize Supabase client
settings = get_settings()
supabase = create_client(settings.supabase_url, settings.supabase_service_role_key)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown."""
    print("🚀 Starting Multi-Tenant SaaS Agent")
    yield
    print("🛑 Shutting down Multi-Tenant SaaS Agent")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Multi-tenant SaaS agent with Supabase, Stripe, and LangGraph",
    lifespan=lifespan,
)

# Add middleware in reverse order (last added = first executed)
app.add_middleware(ErrorHandlingMiddleware)
app.add_middleware(AuditLoggingMiddleware)
app.add_middleware(RateLimitMiddleware, redis_url=settings.redis_url)
app.add_middleware(TenantContextMiddleware)

# Include routers
app.include_router(agents_router)
app.include_router(usage_router)
app.include_router(admin_router)


# ====================
# HEALTH CHECK
# ====================
@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": "0.1.0",
    }




# ====================
# STRIPE WEBHOOK
# ====================
@app.post("/api/v1/webhooks/stripe", tags=["Webhooks"])
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events."""
    from saas_agent.billing.stripe_client import StripeManager
    from saas_agent.billing.webhook_handler import StripeWebhookHandler

    try:
        payload = await request.body()
        signature = request.headers.get("stripe-signature")

        stripe_manager = StripeManager()
        event = stripe_manager.verify_webhook_signature(
            payload.decode(),
            signature,
            settings.stripe_webhook_secret,
        )

        if not event:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid signature",
            )

        # Handle the event
        handler = StripeWebhookHandler(supabase_client=supabase)
        await handler.handle_webhook(event)

        return {"status": "received"}

    except Exception as e:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": str(e)},
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )

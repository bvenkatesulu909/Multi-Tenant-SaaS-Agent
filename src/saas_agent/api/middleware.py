from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from typing import Optional
import time
import redis
from saas_agent.auth.jwt import JWTManager
from saas_agent.auth.api_key import APIKeyManager
from saas_agent.core.config import get_settings


class TenantContextMiddleware(BaseHTTPMiddleware):
    """Extract and verify tenant from JWT or API key."""

    async def dispatch(self, request: Request, call_next):
        # Extract tenant from authorization header
        auth_header = request.headers.get("authorization", "")

        tenant_id = None
        user_id = None
        auth_method = None

        if auth_header.startswith("Bearer "):
            # JWT authentication
            token = auth_header[7:]
            jwt_manager = JWTManager()
            token_data = jwt_manager.verify_token(token)

            if token_data:
                tenant_id = token_data.tenant_id
                user_id = token_data.sub
                auth_method = "jwt"
            else:
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Invalid token"},
                )

        elif auth_header.startswith("Bearer "):
            # API key authentication
            api_key = APIKeyManager.extract_key_from_header(auth_header)
            if api_key:
                # Verify API key in Supabase (requires supabase_client)
                # For now, we'll handle this in dependencies
                auth_method = "api_key"

        if not tenant_id:
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={"detail": "Missing or invalid authentication"},
            )

        # Add to request state
        request.state.tenant_id = tenant_id
        request.state.user_id = user_id
        request.state.auth_method = auth_method

        # Add timing for request tracking
        request.state.start_time = time.time()

        response = await call_next(request)

        # Add processing time header
        process_time = time.time() - request.state.start_time
        response.headers["X-Process-Time"] = str(process_time)

        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Per-tenant rate limiting using Redis token bucket."""

    def __init__(self, app, redis_url: str = None):
        super().__init__(app)
        self.redis_url = redis_url or get_settings().redis_url
        self.redis_client = redis.from_url(self.redis_url)

    async def dispatch(self, request: Request, call_next):
        # Skip rate limiting for health checks
        if request.url.path == "/health":
            return await call_next(request)

        # Get tenant_id from request state (set by TenantContextMiddleware)
        tenant_id = getattr(request.state, "tenant_id", None)

        if not tenant_id:
            # If no tenant, allow request (will fail auth later)
            return await call_next(request)

        # Rate limit key: {tenant_id}:{endpoint}:{window}
        now = int(time.time())
        window = now // 60  # 1-minute window

        endpoint = request.url.path
        limit_key = f"rate_limit:{tenant_id}:{endpoint}:{window}"

        # Increment counter
        current = self.redis_client.incr(limit_key)

        # Set expiry on first increment
        if current == 1:
            self.redis_client.expire(limit_key, 60)

        # Default limit: 60 requests per minute (customizable per tenant)
        limit = 60

        # Add rate limit headers
        remaining = max(0, limit - current)
        response = await call_next(request)

        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-RateLimit-Reset"] = str((window + 1) * 60)

        if current > limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded"},
                headers={
                    "X-RateLimit-Limit": str(limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str((window + 1) * 60),
                },
            )

        return response


class AuditLoggingMiddleware(BaseHTTPMiddleware):
    """Log all API requests to audit table."""

    async def dispatch(self, request: Request, call_next):
        # Store request metadata
        request.state.method = request.method
        request.state.path = request.url.path
        request.state.client_ip = request.client.host if request.client else "unknown"

        response = await call_next(request)

        # Audit logging would happen here (async in background)
        # For now, just pass through
        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """Catch and format errors consistently."""

    async def dispatch(self, request: Request, call_next):
        try:
            response = await call_next(request)
            return response
        except HTTPException as exc:
            return JSONResponse(
                status_code=exc.status_code,
                content={"detail": exc.detail},
            )
        except Exception as exc:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "Internal server error"},
            )

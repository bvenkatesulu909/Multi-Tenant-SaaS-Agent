# Multi-Tenant SaaS Agent

A production-ready multi-tenant SaaS platform built with **Supabase**, **Stripe**, and **LangGraph**. This system provides complete tenant isolation, per-tenant rate limiting, usage-based billing, and comprehensive audit trails.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend (Port 8000)                  │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ Routes: /agents, /usage, /admin, /webhooks              │   │
│  └──────────────────────────────────────────────────────────┘   │
│                          ↓                                       │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ Middleware Stack                                         │   │
│  │ • TenantContextMiddleware → Verify tenant & auth        │   │
│  │ • RateLimitMiddleware → Per-tenant rate limiting        │   │
│  │ • AuditLoggingMiddleware → Log all requests             │   │
│  │ • ErrorHandlingMiddleware → Consistent error response   │   │
│  └──────────────────────────────────────────────────────────┘   │
│                          ↓                                       │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │ LangGraph Multi-Tenant Agent                             │   │
│  │ • Verify tenant and user                                 │   │
│  │ • Check rate limits and budget                          │   │
│  │ • Invoke Claude LLM (Anthropic)                         │   │
│  │ • Track tokens and calculate costs                      │   │
│  │ • Record usage and audit logs                           │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
           ↓                    ↓                    ↓
    ┌────────────────┐   ┌──────────────┐   ┌──────────────────┐
    │ Supabase       │   │ Stripe       │   │ Redis            │
    │ (PostgreSQL)   │   │ (Billing)    │   │ (Rate Limiting)  │
    │ • Tenants      │   │ • Meters     │   │ • Token Buckets  │
    │ • Users        │   │ • Webhooks   │   │ • Cache          │
    │ • Agent Runs   │   │ • Events     │   │                  │
    │ • Audit Logs   │   │              │   │                  │
    │ • Usage Data   │   │              │   │                  │
    └────────────────┘   └──────────────┘   └──────────────────┘
```

## Key Features

### 1. **Multi-Tenant Isolation**
- Row-level security (RLS) in Supabase ensures complete data isolation
- JWT claims verification with tenant_id
- All queries automatically filtered by tenant

### 2. **Per-Tenant Rate Limiting**
- Token bucket algorithm in Redis
- Configurable limits: requests/min, tokens/day, concurrent runs
- Tenant-specific quota management

### 3. **Usage-Based Billing**
- Stripe integration for metered billing
- Automatic token counting and cost calculation
- Monthly invoicing with detailed usage breakdown
- Payment failure handling and tenant suspension

### 4. **Data Partitioning**
- Tenant-scoped tables with foreign keys
- Indexes on tenant_id for query performance
- Immutable audit logs for compliance

### 5. **Comprehensive Audit Trail**
- 3-tier audit system:
  1. API request audit (method, endpoint, status)
  2. Agent execution audit (tokens, cost, status)
  3. Billing audit (payments, invoices, failures)
- Searchable audit queries for compliance reporting

## System Components

### Database Schema (Supabase PostgreSQL)

**Core Tables:**
- `tenants` - Multi-tenant workspace with Stripe integration
- `users` - Users with RBAC (admin, agent_admin, agent_user)
- `api_keys` - API key management with hashing
- `agent_runs` - Agent execution history with tokens and costs
- `usage_metrics` - Monthly usage aggregation
- `rate_limit_counters` - Rolling window rate limit tracking
- `billing_events` - Stripe events and manual adjustments
- `audit_logs` - Immutable audit trail (insert-only)

### API Routes

**Agent Routes:**
- `POST /api/v1/agents/invoke` - Execute agent with a query
- `GET /api/v1/agents/runs` - Get agent run history
- `GET /api/v1/agents/runs/{run_id}` - Get specific run details

**Usage & Billing:**
- `GET /api/v1/usage/metrics` - Current month usage
- `GET /api/v1/usage/cost` - Cost breakdown

**Admin:**
- `GET /api/v1/admin/audit-logs` - View audit trail (admin only)

**Webhooks:**
- `POST /api/v1/webhooks/stripe` - Stripe webhook handler

### Authentication

**JWT Tokens**
```json
{
  "sub": "user_id",
  "tenant_id": "tenant_id",
  "email": "user@example.com",
  "role": "admin|agent_admin|agent_user",
  "iat": 1234567890,
  "exp": 1234571490
}
```

**API Keys**
- SHA256 hashed and stored
- Prefix displayed in UI (first 8 chars)
- Rotation support

## Setup Guide

### Prerequisites
- Python 3.11+
- Docker & Docker Compose
- Supabase project
- Stripe account
- Anthropic API key

### 1. Clone & Install

```bash
cd saas_agent
cp .env.example .env
# Edit .env with your credentials
```

### 2. Supabase Setup

1. Create a Supabase project at https://supabase.com
2. In Supabase SQL editor, run the schema:
   ```sql
   -- Copy contents of src/saas_agent/db/schema.sql
   ```
3. Get your credentials:
   - `SUPABASE_URL`: Project URL
   - `SUPABASE_KEY`: Anon key
   - `SUPABASE_SERVICE_ROLE_KEY`: Service role key

### 3. Stripe Setup

1. Get API keys from https://dashboard.stripe.com/apikeys
2. Create webhook endpoint:
   - URL: `https://your-domain.com/api/v1/webhooks/stripe`
   - Events: `invoice.paid`, `invoice.payment_failed`, `customer.subscription.*`
3. Get webhook secret from webhook details

### 4. Start Development Stack

```bash
docker-compose up -d
```

This starts:
- FastAPI server (http://localhost:8000)
- Redis (port 6379)
- PostgreSQL (port 5432)
- Prometheus (http://localhost:9090)
- Jaeger (http://localhost:16686)

### 5. Test the API

```bash
# Health check
curl http://localhost:8000/health

# Invoke agent (requires valid JWT)
curl -X POST http://localhost:8000/api/v1/agents/invoke \
  -H "Authorization: Bearer <jwt_token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the capital of France?"}'
```

## Usage Examples

### Create a Tenant (via Supabase Admin)

```python
from supabase import create_client

supabase = create_client(url, key)

tenant = supabase.table("tenants").insert({
    "name": "Acme Corp",
    "created_by": "admin-user-id",
    "stripe_customer_id": "cus_...",
    "status": "active",
    "settings": {
        "rate_limits": {
            "requests_per_minute": 60,
            "tokens_per_day": 1000000
        },
        "monthly_budget_usd": 500
    }
}).execute()
```

### Invoke Agent

```bash
curl -X POST http://localhost:8000/api/v1/agents/invoke \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Summarize the benefits of Python for data science"
  }'
```

### Query Agent Runs

```bash
curl http://localhost:8000/api/v1/agents/runs \
  -H "Authorization: Bearer <jwt_token>"
```

### Get Usage Metrics

```bash
curl http://localhost:8000/api/v1/usage/metrics \
  -H "Authorization: Bearer <jwt_token>"
```

## Billing Integration

### How It Works

1. **Usage Tracking**: Each agent run records:
   - Input/output tokens
   - Model cost (based on token counts)
   - Execution time

2. **Monthly Metering**: 
   - Stripe receives meter events via API
   - Cumulative tokens/cost for the month

3. **Invoicing**:
   - Stripe generates invoice on billing date
   - Webhook notifies system of payment status

4. **Failed Payments**:
   - After 3 failures, tenant is suspended
   - API access blocked until payment succeeds

### Pricing Configuration

```python
# In src/saas_agent/core/config.py
pricing_config = {
    "input_token_cost_per_1k": 0.02,
    "output_token_cost_per_1k": 0.06,
    "base_monthly_fee": 29.00,
}
```

## Rate Limiting

### Configuration Per Tenant

```json
{
  "rate_limits": {
    "requests_per_minute": 60,
    "requests_per_hour": 3600,
    "tokens_per_day": 1000000,
    "concurrent_runs": 5
  }
}
```

### Behavior

- **429 Response**: When limit exceeded
- **Headers**: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`
- **Storage**: Redis token buckets (auto-expiring)

## Audit Logging

### Query Audit Trail

```python
# All agent runs by a user
supabase.table("audit_logs").select("*").eq(
    "tenant_id", "tenant_123"
).eq("user_id", "user_456").execute()

# Cost by user (for chargeback)
supabase.table("audit_logs").select("*").eq(
    "tenant_id", "tenant_123"
).eq("action", "agent_run_completed").execute()
```

### Audit Events

| Action | Resource Type | Logged Data |
|--------|---------------|------------|
| `agent_run_completed` | agent | tokens_used, cost, status |
| `api_call` | api | method, endpoint, status_code |
| `auth_login` | auth | ip_address, timestamp |
| `settings_changed` | settings | old_value, new_value |
| `payment_received` | billing | amount, invoice_id |

## Security Considerations

### Data Isolation
- ✅ Row-level security enforces tenant boundaries
- ✅ Service role required for admin operations
- ✅ All queries filtered by tenant_id

### Authentication
- ✅ JWT tokens with tenant claims
- ✅ API key hashing (SHA256)
- ✅ Token expiration (24 hours default)

### Payment
- ✅ PCI compliance via Stripe (no card storage)
- ✅ Webhook signature verification
- ✅ Idempotent payment processing

### Audit
- ✅ Immutable audit logs (insert-only)
- ✅ All user actions logged
- ✅ Cost tracking for billing disputes

## Monitoring & Observability

### Prometheus Metrics
- API request latency (histogram)
- Agent invocation success/failure rate
- Token consumption per tenant
- Stripe webhook processing time

### Jaeger Tracing
- Distributed tracing for agent workflow
- LangGraph node execution timing
- Database query tracing
- Stripe API call tracing

### Health Checks
- `/health` endpoint
- Database connectivity
- Redis connectivity
- Stripe API connectivity

## Production Deployment

### Kubernetes

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/ingress.yaml
```

### Environment Variables

Set in Kubernetes secrets:
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `STRIPE_API_KEY`
- `STRIPE_WEBHOOK_SECRET`
- `ANTHROPIC_API_KEY`
- `JWT_SECRET` (generate with `openssl rand -hex 32`)
- `REDIS_URL` (use managed Redis like ElastiCache)

### Database Backups

- Supabase: Automated daily backups
- Point-in-time recovery: Last 30 days
- Manual backups before major changes

### Monitoring

- CloudWatch alarms for error rates
- Datadog for distributed tracing
- PagerDuty for critical alerts
- Weekly audit log review

## Testing

### Run Tests

```bash
pytest tests/ -v
```

### Test Coverage

- Multi-tenant isolation (SQL-level)
- Rate limiting edge cases
- Billing calculation accuracy
- JWT token validation
- API error handling

## Troubleshooting

### Common Issues

**401 Unauthorized**
- Check JWT token not expired
- Verify tenant_id in token claims
- Confirm Supabase service role key

**429 Too Many Requests**
- Wait for rate limit window to reset
- Check tenant settings for limits
- Review usage metrics

**Stripe Webhook Failures**
- Verify webhook secret matches
- Check firewall/network access
- Review webhook logs in Stripe dashboard

### Debug Mode

```bash
DEBUG=true ENVIRONMENT=development docker-compose up
```

Enables:
- Detailed error messages
- SQL query logging
- HTTP request/response logging
- Agent execution tracing

## Contributing

See CONTRIBUTING.md for development guidelines.

## License

MIT License - See LICENSE file

## Support

- Issues: GitHub Issues
- Documentation: docs/
- Email: support@example.com

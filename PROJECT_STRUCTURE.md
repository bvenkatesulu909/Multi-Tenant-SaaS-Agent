# Project Structure

Complete breakdown of the Multi-Tenant SaaS Agent architecture and file organization.

## Directory Tree

```
saas_agent/
├── src/saas_agent/                 # Main application package
│   ├── __init__.py                 # Package initialization
│   ├── main.py                     # FastAPI app entry point
│   │
│   ├── core/
│   │   └── config.py              # Configuration management (Pydantic Settings)
│   │
│   ├── db/
│   │   ├── schema.sql             # PostgreSQL schema with RLS policies
│   │   └── migrations/            # Alembic migrations (future)
│   │
│   ├── auth/
│   │   ├── jwt.py                 # JWT token management
│   │   ├── api_key.py             # API key generation & verification
│   │   └── roles.py               # RBAC decorators (future)
│   │
│   ├── api/
│   │   ├── middleware.py          # Tenant context, rate limiting, audit, error handling
│   │   ├── dependencies.py        # FastAPI dependency injection
│   │   └── routes/
│   │       ├── agents.py          # Agent invocation routes (future)
│   │       ├── usage.py           # Usage metrics routes (future)
│   │       ├── admin.py           # Admin routes (future)
│   │       └── webhooks.py        # Webhook handlers (future)
│   │
│   ├── agents/
│   │   ├── tenant_agent.py        # LangGraph multi-tenant agent
│   │   ├── cost_estimator.py      # Token counting & cost calc (future)
│   │   └── retriever.py           # Tenant-isolated RAG (future)
│   │
│   ├── billing/
│   │   ├── stripe_client.py       # Stripe API wrapper
│   │   ├── metering.py            # Usage event tracking (future)
│   │   └── webhook_handler.py     # Stripe webhook processor
│   │
│   ├── audit/
│   │   ├── logger.py              # Audit event logging
│   │   └── repository.py          # Audit query helpers (future)
│   │
│   ├── repositories/
│   │   ├── base.py                # TenantRepository base class (future)
│   │   ├── agent_runs.py          # Agent run CRUD (future)
│   │   ├── usage_metrics.py       # Usage aggregation (future)
│   │   └── billing_events.py      # Billing event tracking (future)
│   │
│   ├── utils/
│   │   ├── encryption.py          # Data encryption utilities (future)
│   │   ├── rate_limiter.py        # Redis token bucket (future)
│   │   └── validators.py          # Input validators (future)
│   │
│   └── observability/
│       ├── metrics.py             # Prometheus metrics (future)
│       └── tracing.py             # Jaeger tracing (future)
│
├── tests/                          # Test suite
│   ├── test_tenant_isolation.py   # Multi-tenant security tests
│   ├── test_billing.py            # Billing logic tests
│   ├── test_agent.py              # Agent execution tests (future)
│   └── conftest.py                # Pytest fixtures (future)
│
├── k8s/                            # Kubernetes manifests
│   ├── namespace.yaml             # Namespace definition (future)
│   ├── deployment.yaml            # API deployment (future)
│   ├── service.yaml               # Service definition (future)
│   ├── ingress.yaml               # Ingress rules (future)
│   └── hpa.yaml                   # Horizontal Pod Autoscaler (future)
│
├── docs/                           # Documentation (future)
│   ├── ARCHITECTURE.md            # Detailed architecture
│   ├── API.md                     # API reference
│   └── DEPLOYMENT.md              # Production deployment
│
├── pyproject.toml                 # Project metadata & dependencies
├── Dockerfile                     # Container image
├── docker-compose.yml             # Local dev stack
├── .env.example                   # Environment template
├── .gitignore                     # Git ignore rules
├── README.md                      # Main documentation
├── GETTING_STARTED.md             # Quick start guide
└── PROJECT_STRUCTURE.md           # This file

```

## Core Components Explained

### 1. FastAPI Application (`src/saas_agent/main.py`)

**Purpose**: Entry point for the REST API server

**Responsibilities**:
- Initialize FastAPI app with middleware stack
- Define routes for agents, usage, admin, webhooks
- Connect to Supabase via service client
- Set up health checks and error handling

**Key Routes**:
```
POST   /api/v1/agents/invoke          → Invoke agent
GET    /api/v1/agents/runs            → Run history
GET    /api/v1/agents/runs/{run_id}   → Run details
GET    /api/v1/usage/metrics          → Usage data
GET    /api/v1/usage/cost             → Cost breakdown
GET    /api/v1/admin/audit-logs       → Audit trail
POST   /api/v1/webhooks/stripe        → Stripe webhooks
GET    /health                        → Health check
```

### 2. Middleware Stack (`src/saas_agent/api/middleware.py`)

**Execution Order** (top-down):
1. **TenantContextMiddleware**: Extract & verify tenant from JWT/API key
2. **RateLimitMiddleware**: Enforce per-tenant rate limits
3. **AuditLoggingMiddleware**: Track all requests
4. **ErrorHandlingMiddleware**: Consistent error responses

### 3. Authentication (`src/saas_agent/auth/`)

**JWT Module** (`jwt.py`):
- Token generation with tenant claims
- Token verification and expiration
- Tenant ID extraction

**API Key Module** (`api_key.py`):
- Generate random API keys
- SHA256 hashing for storage
- Verification against stored hash

### 4. Multi-Tenant Agent (`src/saas_agent/agents/tenant_agent.py`)

**Architecture**: LangGraph workflow with 8 nodes

```
START
  ↓
[verify_tenant] → Check tenant exists and is active
  ↓
[check_rate_limit] → Verify tenant hasn't exceeded rate limits
  ↓
[check_budget] → Confirm available monthly budget
  ↓
[estimate_cost] → Estimate tokens & cost
  ↓
[invoke_llm] → Call Claude model via Anthropic API
  ↓
[record_usage] → Write to agent_runs & usage_metrics
  ↓
[audit_log] → Log to audit_logs table
  ↓
END
```

**Tenant Isolation**:
- Every state includes `tenant_id` and `user_id`
- Database queries filtered by tenant
- Cost tracking per tenant
- Audit trails per tenant

### 5. Stripe Integration (`src/saas_agent/billing/`)

**Stripe Client** (`stripe_client.py`):
- Wrapper around Stripe Python SDK
- Methods for customers, subscriptions, invoices
- Meter event submission for usage billing

**Webhook Handler** (`webhook_handler.py`):
- Processes Stripe events (invoice.paid, payment_failed, etc.)
- Updates tenant status
- Records billing events
- Handles subscription lifecycle

### 6. Audit Logging (`src/saas_agent/audit/logger.py`)

**3-Tier System**:
1. **API Audit**: Method, endpoint, status code, IP
2. **Agent Audit**: Tokens used, cost, execution time, status
3. **Billing Audit**: Payment events, invoices, failures

**Features**:
- Immutable logs (INSERT only, no UPDATE/DELETE)
- Searchable by tenant, user, action, resource
- Compliance-ready format

### 7. Database Schema (`src/saas_agent/db/schema.sql`)

**Core Tables**:
- `tenants`: Workspace with Stripe integration
- `users`: RBAC with tenant scope
- `api_keys`: API key management
- `agent_runs`: Execution history with tokens & cost
- `usage_metrics`: Monthly aggregation
- `rate_limit_counters`: Rolling window tracking
- `billing_events`: Stripe events
- `audit_logs`: Immutable audit trail

**Security**:
- Row-Level Security on all tables
- Tenant isolation via RLS policies
- Service role bypass for admin operations

### 8. Configuration (`src/saas_agent/core/config.py`)

**Settings Management**:
- Pydantic BaseSettings for type-safe config
- Environment variable loading
- Sensible defaults
- Multi-environment support (dev, staging, prod)

**Includes**:
- Supabase credentials
- Stripe API keys
- JWT configuration
- Redis connection
- Pricing config
- Rate limit defaults

## Data Flow Example: Agent Invocation

```
User Request
    ↓
[TenantContextMiddleware] → Extract JWT, verify tenant
    ↓
[RateLimitMiddleware] → Check Redis token bucket
    ↓
POST /api/v1/agents/invoke
    ↓
Dependencies.get_current_user() → Verify user
    ↓
MultiTenantAgent.invoke()
    ├─→ verify_tenant_node: Check tenant status
    ├─→ check_rate_limit_node: Verify API limits
    ├─→ check_budget_node: Confirm budget available
    ├─→ estimate_cost_node: Calculate token cost
    ├─→ invoke_llm_node: Call Claude model
    ├─→ record_usage_node: Write to Supabase
    ├─→ audit_log_node: Log to audit trail
    └─→ END
    ↓
Database Updates
    ├─→ INSERT agent_runs
    ├─→ UPSERT usage_metrics
    └─→ INSERT audit_logs
    ↓
Response to Client
    └─→ { run_id, status, response, cost, tokens_used }
```

## Testing Strategy

**Test Coverage**:
- **Unit Tests**: JWT, API keys, billing calculations
- **Integration Tests**: Stripe webhooks, Supabase queries
- **E2E Tests**: Full agent workflow with isolation
- **Security Tests**: Multi-tenant isolation, RBAC

**Key Test Files**:
- `test_tenant_isolation.py`: JWT, API key, RBAC
- `test_billing.py`: Cost calculations, Stripe integration

## Deployment Targets

### Local Development
- Docker Compose with 7 services
- PostgreSQL for schema testing
- Redis for rate limiting
- Prometheus/Jaeger for observability

### Production (Kubernetes)
- Container image from Dockerfile
- Managed Supabase (PostgreSQL)
- Managed Redis (ElastiCache/MemoryDB)
- CloudWatch for logging
- API Gateway for Stripe webhooks

## Environment Setup

### Required Environment Variables
```
SUPABASE_URL=https://...
SUPABASE_KEY=eyJ...
SUPABASE_SERVICE_ROLE_KEY=eyJ...
STRIPE_API_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
ANTHROPIC_API_KEY=sk-ant-...
JWT_SECRET=your-secret
```

### Optional
```
ENVIRONMENT=development|staging|production
DEBUG=true|false
REDIS_URL=redis://...
```

## Dependency Tree

**Core Libraries**:
- `fastapi` → REST API framework
- `pydantic` → Data validation
- `supabase-py` → Supabase client
- `stripe` → Payment processing
- `langgraph` → Agent orchestration
- `langchain` → LLM chains
- `langchain-anthropic` → Claude integration
- `redis` → Rate limiting cache
- `pyjwt` → JWT tokens
- `sqlalchemy` → ORM for migrations

**Dev Dependencies**:
- `pytest` → Testing framework
- `pytest-asyncio` → Async test support
- `pytest-cov` → Coverage reports
- `black` → Code formatting
- `ruff` → Linting
- `mypy` → Type checking

## Future Enhancements

**Phase 1 (Current)**:
- ✅ Core multi-tenant structure
- ✅ JWT & API key auth
- ✅ LangGraph agent
- ✅ Stripe integration
- ✅ Audit logging

**Phase 2 (Planned)**:
- TenantRepository pattern for all models
- Advanced RAG with tenant-isolated vector DB
- Usage metering for per-feature billing
- Custom agent configurations per tenant
- Admin dashboard

**Phase 3 (Future)**:
- Multi-region deployment
- Advanced analytics & reporting
- Custom LLM model selection
- Plugin system for extensibility
- SLA management & guarantees

## Performance Considerations

**Optimization Points**:
1. **Database**: Indexes on tenant_id, created_at
2. **Cache**: Redis for rate limits, frequently accessed settings
3. **Queries**: Use `.single()` for tenant lookups, paginate large results
4. **Concurrency**: FastAPI handles async/await natively

**Monitoring**:
- Prometheus metrics for request latency
- Jaeger tracing for workflow performance
- CloudWatch logs for errors
- Datadog APM for production

## Security Architecture

**Layers**:
1. **Transport**: HTTPS/TLS in production
2. **Authentication**: JWT + API keys with rotation
3. **Authorization**: JWT claims + RLS policies
4. **Data**: Encrypted at rest (via Supabase)
5. **Audit**: Immutable logs for compliance

**Compliance**:
- GDPR data isolation
- PCI compliance via Stripe
- SOC 2 readiness (audit logs)
- HIPAA compatible architecture

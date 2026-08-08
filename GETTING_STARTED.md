# Getting Started with Multi-Tenant SaaS Agent

This guide walks you through setting up and running the multi-tenant SaaS agent platform locally.

## Prerequisites

- **Python 3.11+** (check with `python --version`)
- **Docker & Docker Compose** (check with `docker --version` and `docker-compose --version`)
- **Git** for version control
- **Accounts:**
  - Supabase (https://supabase.com) - Free tier OK
  - Stripe (https://stripe.com) - Test mode OK
  - Anthropic (https://console.anthropic.com) - For Claude API

## Step 1: Clone & Setup Project

```bash
# Clone the repository
git clone <repo-url>
cd saas_agent

# Create Python virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -e .
```

## Step 2: Configure Supabase

### 2.1 Create Supabase Project

1. Go to https://supabase.com/dashboard
2. Click "New Project"
3. Fill in project details:
   - **Name**: `saas-agent-dev`
   - **Database Password**: Save this!
   - **Region**: Choose closest to you
4. Wait for project to initialize (~2 minutes)

### 2.2 Get Your Credentials

1. Go to **Settings** → **API**
2. Copy these values:
   ```
   Project URL: https://your-project.supabase.co
   Anon Key: (copy the anon public key)
   Service Role Key: (copy the service role key)
   ```
3. Save these - you'll need them next

### 2.3 Initialize Database Schema

1. In Supabase, go to **SQL Editor**
2. Click "New Query"
3. Open `src/saas_agent/db/schema.sql` and copy entire contents
4. Paste into SQL editor and click **Run**
5. Wait for schema creation to complete

## Step 3: Configure Stripe

### 3.1 Get Stripe API Keys

1. Go to https://dashboard.stripe.com/test/apikeys
2. Copy **Secret key** (starts with `sk_test_`)
3. Copy **Publishable key** (starts with `pk_test_`)

### 3.2 Create Webhook Endpoint

1. Go to **Webhooks** in Stripe dashboard
2. Click "Add an endpoint"
3. For **Endpoint URL**, use:
   - Local: `http://localhost:8000/api/v1/webhooks/stripe`
   - Production: `https://your-domain.com/api/v1/webhooks/stripe`
4. Select events to send:
   - `invoice.paid`
   - `invoice.payment_failed`
   - `customer.subscription.created`
   - `customer.subscription.deleted`
   - `customer.subscription.updated`
5. Click **Add endpoint**
6. Click the endpoint to view **Signing secret** (starts with `whsec_`)

## Step 4: Configure Environment

### 4.1 Create .env File

```bash
# Copy example to .env
cp .env.example .env
```

### 4.2 Edit .env with Your Values

```bash
# Supabase credentials
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9... (anon key)
SUPABASE_SERVICE_ROLE_KEY=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9... (service role key)

# Stripe credentials
STRIPE_API_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...

# Anthropic
ANTHROPIC_API_KEY=sk-ant-...

# JWT (generate random string - change for production!)
JWT_SECRET=your-super-secret-key-at-least-32-chars-long

# Other
ENVIRONMENT=development
DEBUG=true
REDIS_URL=redis://localhost:6379/0
```

## Step 5: Start the Application

### Option A: Using Docker Compose (Recommended)

```bash
# Start all services
docker-compose up -d

# Check if services are running
docker-compose ps

# View logs
docker-compose logs -f saas-agent-api
```

Services will be available at:
- **API**: http://localhost:8000
- **Docs**: http://localhost:8000/docs
- **Redis**: localhost:6379
- **PostgreSQL**: localhost:5432
- **Prometheus**: http://localhost:9090
- **Jaeger**: http://localhost:16686

### Option B: Manual Setup (Development)

```bash
# Install Redis locally if needed
# macOS: brew install redis
# Or use: docker run -d -p 6379:6379 redis:7-alpine

# Start the API server
python -m uvicorn src.saas_agent.main:app --reload

# In another terminal, start Stripe webhook listener (optional)
# stripe listen --forward-to localhost:8000/api/v1/webhooks/stripe
```

## Step 6: Test the Setup

### 6.1 Health Check

```bash
curl http://localhost:8000/health
```

Expected response:
```json
{"status": "ok", "service": "Multi-Tenant SaaS Agent", "version": "0.1.0"}
```

### 6.2 Check Swagger Docs

Open http://localhost:8000/docs in your browser. You should see all API endpoints.

### 6.3 Create Test Data

```bash
# Create a test tenant in Supabase
# Go to Supabase → Table Editor → tenants → Insert row

# Fill in:
# - name: "Test Company"
# - created_by: (any UUID, e.g., 123e4567-e89b-12d3-a456-426614174000)
# - status: "active"
# - stripe_customer_id: "cus_test_123"
# Leave others as defaults
```

### 6.4 Generate a JWT Token

```python
# Run this in Python terminal
from saas_agent.auth.jwt import JWTManager
from uuid import uuid4

jwt_manager = JWTManager()
token = jwt_manager.create_token(
    user_id=str(uuid4()),
    tenant_id="your-test-tenant-id",  # Use the UUID from test tenant
    email="test@example.com",
    role="admin"
)
print(f"Authorization: Bearer {token}")
```

### 6.5 Test Agent Invocation

```bash
# Replace with your JWT token and tenant ID
curl -X POST http://localhost:8000/api/v1/agents/invoke \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is the capital of France?"
  }'
```

Expected response:
```json
{
  "run_id": "uuid...",
  "status": "completed",
  "response": "The capital of France is Paris...",
  "tokens_used": 150,
  "cost_usd": 0.01,
  "execution_time_ms": 1234.5
}
```

### 6.6 Check Usage Metrics

```bash
curl http://localhost:8000/api/v1/usage/metrics \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

## Step 7: Explore Features

### View Agent Run History

```bash
curl http://localhost:8000/api/v1/agents/runs \
  -H "Authorization: Bearer <jwt_token>"
```

### Get Cost Breakdown

```bash
curl "http://localhost:8000/api/v1/usage/cost?days=7" \
  -H "Authorization: Bearer <jwt_token>"
```

### View Audit Logs (Admin)

```bash
curl http://localhost:8000/api/v1/admin/audit-logs \
  -H "Authorization: Bearer <jwt_token>"
```

## Step 8: Simulate Stripe Events (Optional)

If you want to test Stripe webhook handling locally:

```bash
# Install Stripe CLI
# macOS: brew install stripe/stripe-cli/stripe
# Or download from: https://stripe.com/docs/stripe-cli

# Login to Stripe account
stripe login

# Forward webhooks to local API
stripe listen --forward-to http://localhost:8000/api/v1/webhooks/stripe

# In another terminal, trigger test events
stripe trigger invoice.paid

# Check Supabase to see billing_events recorded
```

## Step 9: Run Tests

```bash
# Install test dependencies
pip install -e ".[dev]"

# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html
```

## Troubleshooting

### ❌ "Connection refused" for Supabase

**Solution**: Check that `SUPABASE_URL` and `SUPABASE_KEY` are correct in `.env`

```bash
# Verify connectivity
curl https://your-project.supabase.co/rest/v1/health
```

### ❌ "Redis connection error"

**Solution**: Ensure Redis is running

```bash
# Check if Redis is running
docker-compose ps | grep redis

# If not running:
docker-compose up -d redis
```

### ❌ "Invalid token" error

**Solution**: Generate a new JWT token with correct tenant_id

```python
from saas_agent.auth.jwt import JWTManager
jwt_manager = JWTManager()
# Make sure tenant_id matches what you created in Supabase
```

### ❌ "Anthropic API error"

**Solution**: Check that `ANTHROPIC_API_KEY` is valid

```bash
# Test Anthropic connection
curl https://api.anthropic.com/v1/messages \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -d '{"model": "claude-3-5-sonnet-20241022", "max_tokens": 10, "messages": [{"role": "user", "content": "test"}]}'
```

## Next Steps

1. **Read the Architecture**: Review `README.md` for system design
2. **Explore the Code**: Look at `src/saas_agent/` structure
3. **Run Integration Tests**: `pytest tests/test_*.py -v`
4. **Create More Tenants**: Populate Supabase with test data
5. **Deploy to Production**: Follow deployment guide in `README.md`

## Quick Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | Check API health |
| `/api/v1/agents/invoke` | POST | Run agent |
| `/api/v1/agents/runs` | GET | View run history |
| `/api/v1/usage/metrics` | GET | Current usage |
| `/api/v1/usage/cost` | GET | Cost breakdown |
| `/api/v1/admin/audit-logs` | GET | Audit trail |
| `/api/v1/webhooks/stripe` | POST | Stripe webhooks |

## Environment Variables

| Variable | Required | Example |
|----------|----------|---------|
| `SUPABASE_URL` | Yes | `https://abc.supabase.co` |
| `SUPABASE_KEY` | Yes | `eyJhbGc...` |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | `eyJhbGc...` |
| `STRIPE_API_KEY` | Yes | `sk_test_...` |
| `STRIPE_WEBHOOK_SECRET` | Yes | `whsec_test_...` |
| `ANTHROPIC_API_KEY` | Yes | `sk-ant-...` |
| `JWT_SECRET` | Yes | `your-secret-key` |
| `REDIS_URL` | No | `redis://localhost:6379` |
| `ENVIRONMENT` | No | `development` |
| `DEBUG` | No | `true` |

## Support

If you get stuck:
1. Check the logs: `docker-compose logs -f`
2. Review `README.md` for detailed documentation
3. Check code comments in `src/saas_agent/`
4. Look at test files for usage examples

Happy building! 🚀

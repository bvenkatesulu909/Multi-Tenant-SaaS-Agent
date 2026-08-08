# Quick Reference Guide

## 🎯 One-Minute Setup

```bash
# 1. Navigate to project
cd saas_agent

# 2. Copy environment template
cp .env.example .env

# 3. Edit .env with your credentials (see GETTING_STARTED.md for details)
# SUPABASE_URL, STRIPE_API_KEY, ANTHROPIC_API_KEY, etc.

# 4. Start services
docker-compose up -d

# 5. Test
curl http://localhost:8000/health
```

## 📋 Startup Checklist

- [ ] Supabase project created with schema deployed
- [ ] Stripe test account configured with webhook
- [ ] Anthropic API key obtained
- [ ] `.env` file filled with all credentials
- [ ] Docker and Docker Compose installed
- [ ] Run `docker-compose up -d`
- [ ] Test `/health` endpoint returns 200
- [ ] Generate JWT token
- [ ] Call `/api/v1/agents/invoke` successfully
- [ ] Check Supabase for `agent_runs` and `audit_logs` entries

## 🔑 Environment Variables Needed

**Required:**
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=eyJhbGc...
SUPABASE_SERVICE_ROLE_KEY=eyJhbGc...
STRIPE_API_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_test_...
STRIPE_PUBLISHABLE_KEY=pk_test_...
ANTHROPIC_API_KEY=sk-ant-...
JWT_SECRET=your-random-secret-key
```

**Optional:**
```
ENVIRONMENT=development
DEBUG=true
REDIS_URL=redis://localhost:6379/0
```

## 🌐 API Endpoints Quick Reference

| Endpoint | Description | Auth |
|----------|-------------|------|
| `GET /health` | Health check | None |
| `POST /api/v1/agents/invoke` | Run agent | JWT |
| `GET /api/v1/agents/runs` | Run history | JWT |
| `GET /api/v1/agents/runs/{id}` | Run details | JWT |
| `GET /api/v1/usage/metrics` | Current usage | JWT |
| `GET /api/v1/usage/cost` | Cost breakdown | JWT |
| `GET /api/v1/admin/audit-logs` | Audit trail | JWT + Admin |
| `POST /api/v1/webhooks/stripe` | Stripe webhooks | Signature |

## 🔐 JWT Token Quick Generation

```python
from saas_agent.auth.jwt import JWTManager
from uuid import uuid4

jwt_manager = JWTManager()
token = jwt_manager.create_token(
    user_id=str(uuid4()),
    tenant_id="YOUR-TENANT-ID",
    email="user@example.com",
    role="admin"
)
print(f"Bearer {token}")
```

## 🐳 Docker Commands

```bash
# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f saas-agent-api

# Restart API server
docker-compose restart saas-agent-api

# Execute SQL in PostgreSQL
docker-compose exec postgres psql -U postgres -d saas_agent

# View Redis keys
docker-compose exec redis redis-cli KEYS '*'

# Remove all data (CAREFUL!)
docker-compose down -v
```

## 🧪 Testing Quick Commands

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_tenant_isolation.py -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html

# Run specific test
pytest tests/test_tenant_isolation.py::TestTenantIsolation::test_jwt_token_contains_tenant_id -v
```

## 📊 Database Queries

### Supabase SQL Editor

```sql
-- View all tenants
SELECT id, name, status, created_at FROM tenants;

-- View users for a tenant
SELECT id, email, role FROM users WHERE tenant_id = 'TENANT-ID';

-- View agent runs for a tenant
SELECT id, status, tokens_used, model_cost_usd, started_at 
FROM agent_runs 
WHERE tenant_id = 'TENANT-ID' 
ORDER BY started_at DESC;

-- View audit logs
SELECT action, resource_type, status, created_at 
FROM audit_logs 
WHERE tenant_id = 'TENANT-ID' 
ORDER BY created_at DESC;

-- View usage metrics
SELECT * FROM usage_metrics 
WHERE tenant_id = 'TENANT-ID';
```

## 🔍 Debugging Tips

**Check API logs:**
```bash
docker-compose logs -f saas-agent-api | grep "ERROR\|WARNING"
```

**Test Supabase connection:**
```python
from supabase import create_client
import os

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")
supabase = create_client(url, key)
print(supabase.table("tenants").select("*").execute())
```

**Test Stripe connection:**
```python
import stripe
stripe.api_key = "sk_test_..."
print(stripe.Account.retrieve())
```

**Test Anthropic connection:**
```python
from anthropic import Anthropic
client = Anthropic(api_key="sk-ant-...")
msg = client.messages.create(
    model="claude-3-5-sonnet-20241022",
    max_tokens=100,
    messages=[{"role": "user", "content": "test"}]
)
print(msg.content[0].text)
```

## 📈 Monitoring

**Prometheus Metrics** (http://localhost:9090):
- `http_requests_total` - Total API requests
- `http_request_duration_seconds` - Request latency
- `agent_invocations_total` - Agent calls
- `agent_cost_usd` - Total cost by tenant

**Jaeger Tracing** (http://localhost:16686):
- Agent workflow execution flow
- Database query timing
- LLM API latency

## 📱 Mobile Testing

### Test against local API from mobile:

1. Get your machine's IP:
   ```bash
   # Windows: ipconfig | findstr IPv4
   # Mac/Linux: ifconfig | grep "inet "
   ```

2. Replace localhost with IP:
   ```bash
   curl http://192.168.x.x:8000/health
   ```

3. Update Stripe webhook URL if testing mobile payments

## 🚀 Common Operations

### Create a Tenant
```python
from supabase import create_client
import os
from uuid import uuid4

supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))

tenant = supabase.table("tenants").insert({
    "name": "New Tenant",
    "created_by": str(uuid4()),
    "status": "active",
    "stripe_customer_id": "cus_ABC123"
}).execute()

print(f"Created tenant: {tenant.data[0]['id']}")
```

### Invoke Agent
```bash
TENANT_ID="your-tenant-id"
TOKEN="your-jwt-token"

curl -X POST http://localhost:8000/api/v1/agents/invoke \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the capital of France?"}'
```

### Check Usage
```bash
TOKEN="your-jwt-token"

curl http://localhost:8000/api/v1/usage/metrics \
  -H "Authorization: Bearer $TOKEN" | jq .

curl "http://localhost:8000/api/v1/usage/cost?days=7" \
  -H "Authorization: Bearer $TOKEN" | jq .
```

### View Audit Trail
```bash
TOKEN="your-jwt-token"

curl http://localhost:8000/api/v1/admin/audit-logs \
  -H "Authorization: Bearer $TOKEN" | jq .
```

## 🎓 Learning Resources

1. **FastAPI**: https://fastapi.tiangolo.com/
2. **LangGraph**: https://langchain-ai.github.io/langgraph/
3. **Supabase**: https://supabase.com/docs
4. **Stripe**: https://stripe.com/docs/api
5. **Anthropic**: https://docs.anthropic.com/

## 🆘 Common Errors & Solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `Connection refused` | Service not running | `docker-compose up -d` |
| `Invalid token` | Token expired | Generate new JWT |
| `429 Too Many Requests` | Rate limit exceeded | Wait or check config |
| `Supabase error` | Wrong credentials | Verify .env variables |
| `Stripe error` | Invalid API key | Check Stripe dashboard |
| `Redis error` | Redis not running | `docker-compose up -d redis` |

## 📞 Need Help?

1. Check **GETTING_STARTED.md** for setup guide
2. Review **README.md** for full documentation
3. Check **PROJECT_STRUCTURE.md** for architecture
4. Run tests: `pytest tests/ -v`
5. Check logs: `docker-compose logs -f`

---

**Last Updated:** 2024
**Version:** 0.1.0

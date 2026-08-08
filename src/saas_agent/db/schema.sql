-- Multi-Tenant SaaS Agent Schema
-- All tables support row-level security for tenant isolation

-- Create UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "citext";

-- ====================
-- TENANTS TABLE
-- ====================
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name TEXT NOT NULL,
    created_by UUID NOT NULL,
    stripe_customer_id TEXT UNIQUE,
    stripe_subscription_id TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'cancelled')),
    settings JSONB DEFAULT '{
        "rate_limits": {
            "requests_per_minute": 60,
            "requests_per_hour": 3600,
            "tokens_per_day": 1000000,
            "concurrent_runs": 5
        },
        "monthly_budget_usd": 500,
        "feature_flags": ["basic_models"]
    }'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- ====================
-- USERS TABLE
-- ====================
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email CITEXT UNIQUE NOT NULL,
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'agent_user' CHECK (role IN ('admin', 'agent_admin', 'agent_user')),
    is_active BOOLEAN DEFAULT true,
    last_login_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_users_tenant_id ON users(tenant_id);
CREATE INDEX idx_users_email ON users(email);

-- ====================
-- API KEYS TABLE
-- ====================
CREATE TABLE api_keys (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    key_hash TEXT UNIQUE NOT NULL,
    key_prefix TEXT NOT NULL,
    name TEXT NOT NULL,
    last_used_at TIMESTAMP WITH TIME ZONE,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    expires_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_api_keys_tenant_id ON api_keys(tenant_id);
CREATE INDEX idx_api_keys_key_hash ON api_keys(key_hash);

-- ====================
-- AGENT RUNS TABLE (Core Agent Execution)
-- ====================
CREATE TABLE agent_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE SET NULL,
    agent_config_id TEXT NOT NULL,
    input_text TEXT NOT NULL,
    output_text TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    tokens_used INT DEFAULT 0,
    input_tokens INT DEFAULT 0,
    output_tokens INT DEFAULT 0,
    model_cost_usd DECIMAL(10, 6) DEFAULT 0,
    execution_time_ms INT,
    error_message TEXT,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_agent_runs_tenant_id ON agent_runs(tenant_id);
CREATE INDEX idx_agent_runs_user_id ON agent_runs(user_id);
CREATE INDEX idx_agent_runs_status ON agent_runs(status);
CREATE INDEX idx_agent_runs_created ON agent_runs(started_at DESC);

-- ====================
-- USAGE METRICS TABLE
-- ====================
CREATE TABLE usage_metrics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    billing_period DATE NOT NULL,
    api_calls INT DEFAULT 0,
    tokens_consumed INT DEFAULT 0,
    total_cost_usd DECIMAL(10, 2) DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    UNIQUE(tenant_id, billing_period)
);

CREATE INDEX idx_usage_metrics_tenant_id ON usage_metrics(tenant_id);
CREATE INDEX idx_usage_metrics_period ON usage_metrics(billing_period);

-- ====================
-- RATE LIMIT COUNTERS TABLE
-- ====================
CREATE TABLE rate_limit_counters (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    metric_type TEXT NOT NULL,
    window_start TIMESTAMP WITH TIME ZONE NOT NULL,
    count INT DEFAULT 0,
    quota_limit INT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_rate_limit_tenant_metric ON rate_limit_counters(tenant_id, metric_type);

-- ====================
-- BILLING EVENTS TABLE
-- ====================
CREATE TABLE billing_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL CHECK (event_type IN ('usage_tracked', 'invoice_issued', 'payment_failed', 'payment_succeeded')),
    stripe_event_id TEXT UNIQUE,
    amount_usd DECIMAL(10, 2),
    metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_billing_events_tenant_id ON billing_events(tenant_id);
CREATE INDEX idx_billing_events_event_type ON billing_events(event_type);

-- ====================
-- AUDIT LOGS TABLE (Immutable)
-- ====================
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id UUID,
    changes JSONB,
    ip_address INET,
    status TEXT NOT NULL DEFAULT 'success' CHECK (status IN ('success', 'failed')),
    error_details TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_tenant_id ON audit_logs(tenant_id);
CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_action ON audit_logs(action);
CREATE INDEX idx_audit_logs_created ON audit_logs(created_at DESC);

-- ====================
-- ROW-LEVEL SECURITY (RLS) POLICIES
-- ====================

-- Enable RLS on all tables
ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE usage_metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE rate_limit_counters ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Users can see/modify only their tenant data
CREATE POLICY users_tenant_isolation ON users
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid)
    WITH CHECK (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see their own tenant
CREATE POLICY tenants_tenant_isolation ON tenants
    USING (id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's API keys
CREATE POLICY api_keys_tenant_isolation ON api_keys
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's agent runs
CREATE POLICY agent_runs_tenant_isolation ON agent_runs
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's usage metrics
CREATE POLICY usage_metrics_tenant_isolation ON usage_metrics
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's rate limits
CREATE POLICY rate_limit_counters_tenant_isolation ON rate_limit_counters
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's billing events
CREATE POLICY billing_events_tenant_isolation ON billing_events
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Users can see tenant's audit logs
CREATE POLICY audit_logs_tenant_isolation ON audit_logs
    USING (tenant_id = (auth.jwt_claims()->'tenant_id')::uuid);

-- Service role bypasses all RLS policies
CREATE POLICY service_role_bypass ON users
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON tenants
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON api_keys
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON agent_runs
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON usage_metrics
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON rate_limit_counters
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON billing_events
    USING (auth.role() = 'service_role');

CREATE POLICY service_role_bypass ON audit_logs
    USING (auth.role() = 'service_role');

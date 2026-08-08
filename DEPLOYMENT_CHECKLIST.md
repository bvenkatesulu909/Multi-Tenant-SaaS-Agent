# Production Deployment Checklist

Complete checklist for deploying the Multi-Tenant SaaS Agent to production.

## Pre-Deployment (Week Before)

### Infrastructure Setup
- [ ] Provision cloud infrastructure (AWS/GCP/Azure)
- [ ] Set up managed PostgreSQL (Supabase/RDS)
- [ ] Set up managed Redis (ElastiCache/MemoryDB/Cloud Memorystore)
- [ ] Configure VPC, security groups, and network policies
- [ ] Set up SSL/TLS certificates (Let's Encrypt or AWS ACM)
- [ ] Configure DNS records

### External Services
- [ ] Create production Stripe account
- [ ] Set up Stripe webhook endpoints (verify URL is reachable)
- [ ] Create production Anthropic API key
- [ ] Test all API connections locally before deployment

### Kubernetes Setup (if using K8s)
- [ ] Create Kubernetes cluster
- [ ] Install Nginx Ingress Controller
- [ ] Install cert-manager for SSL certificates
- [ ] Install Prometheus for monitoring
- [ ] Install Jaeger for tracing

## Deployment Day

### 1. Database Migration
- [ ] Back up existing database (if applicable)
- [ ] Apply schema.sql to production Supabase
- [ ] Verify all tables created with correct RLS policies
- [ ] Test RLS policies work correctly
- [ ] Create initial admin user and tenant
- [ ] Verify indexes created for performance

### 2. Environment Configuration
- [ ] Set all environment variables in production:
  - [ ] SUPABASE_URL
  - [ ] SUPABASE_SERVICE_ROLE_KEY
  - [ ] STRIPE_API_KEY (production key)
  - [ ] STRIPE_WEBHOOK_SECRET (production secret)
  - [ ] ANTHROPIC_API_KEY (production key)
  - [ ] JWT_SECRET (generate new random key)
  - [ ] REDIS_URL (production Redis)
  - [ ] ENVIRONMENT=production
  - [ ] DEBUG=false
- [ ] Verify no secrets are logged
- [ ] Verify no debug output in production

### 3. Application Deployment

#### If using Docker:
```bash
# Build and push image
docker build -t saas-agent:1.0.0 .
docker tag saas-agent:1.0.0 your-registry/saas-agent:1.0.0
docker push your-registry/saas-agent:1.0.0

# Deploy
docker run -d \
  --name saas-agent-api \
  -p 8000:8000 \
  -e SUPABASE_URL=... \
  -e STRIPE_API_KEY=... \
  your-registry/saas-agent:1.0.0
```

#### If using Kubernetes:
```bash
# Update image and secrets in k8s/deployment.yaml
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml
kubectl apply -f k8s/ingress.yaml

# Verify deployment
kubectl get pods -n saas-agent
kubectl get svc -n saas-agent
kubectl get ingress -n saas-agent
```

### 4. Verification

**Health Checks:**
- [ ] `GET /health` returns 200
- [ ] Verify response includes correct version
- [ ] Check response times (should be < 100ms)

**API Testing:**
- [ ] Generate JWT token
- [ ] Test `/api/v1/agents/invoke` endpoint
- [ ] Verify agent run recorded in Supabase
- [ ] Check audit logs created
- [ ] Verify rate limiting works
- [ ] Test `/api/v1/usage/metrics` returns correct data
- [ ] Test `/api/v1/admin/audit-logs` (admin only)

**Database Verification:**
- [ ] Query `tenants` table
- [ ] Query `users` table
- [ ] Query `agent_runs` table
- [ ] Query `audit_logs` table
- [ ] Verify RLS policies prevent cross-tenant access

**Stripe Verification:**
- [ ] Test webhook delivery
- [ ] Verify webhook signature validation works
- [ ] Check billing events recorded correctly

**Monitoring:**
- [ ] Prometheus metrics collecting (http://prometheus:9090)
- [ ] Jaeger tracing working (http://jaeger:16686)
- [ ] CloudWatch/DataDog logs appearing

### 5. Security Hardening
- [ ] Enable HTTPS/TLS only
- [ ] Configure CORS properly (specific origins only)
- [ ] Enable rate limiting on all endpoints
- [ ] Configure WAF rules
- [ ] Set up DDoS protection
- [ ] Enable audit logging
- [ ] Rotate JWT_SECRET
- [ ] Disable debug mode
- [ ] Configure security headers
- [ ] Test SQL injection protection (RLS)
- [ ] Test authentication bypass attempts
- [ ] Verify no sensitive data in logs

### 6. Performance Optimization
- [ ] Verify database indexes created
- [ ] Enable Redis caching
- [ ] Configure connection pooling
- [ ] Test under load (at least 100 concurrent users)
- [ ] Verify response times < 500ms
- [ ] Check CPU/memory usage normal
- [ ] Configure auto-scaling
- [ ] Set up CDN if applicable

### 7. Backup & Disaster Recovery
- [ ] Configure database backups (daily)
- [ ] Test backup restoration
- [ ] Document recovery procedures
- [ ] Set up point-in-time recovery
- [ ] Store backups in separate region
- [ ] Test failover procedures

### 8. Monitoring & Alerting
- [ ] Set up CloudWatch/DataDog dashboards
- [ ] Create alerts for:
  - [ ] High error rate (> 1%)
  - [ ] High latency (> 1s)
  - [ ] High CPU (> 80%)
  - [ ] High memory (> 80%)
  - [ ] Database connection failures
  - [ ] Redis connection failures
  - [ ] Payment processing failures
  - [ ] Stripe webhook failures
- [ ] Test alert notifications
- [ ] Configure on-call rotation

### 9. Documentation
- [ ] Document deployment procedure
- [ ] Document rollback procedure
- [ ] Document troubleshooting guide
- [ ] Document runbook for incidents
- [ ] Document architecture diagram
- [ ] Document SLA commitments
- [ ] Document support contacts

### 10. Communication
- [ ] Notify stakeholders of deployment
- [ ] Announce to customers (if applicable)
- [ ] Post status page message
- [ ] Prepare communication for issues
- [ ] Have support team on standby

## Post-Deployment (24 hours)

### Monitoring
- [ ] Monitor error rates
- [ ] Monitor performance metrics
- [ ] Monitor database health
- [ ] Monitor Stripe webhook delivery
- [ ] Monitor resource usage
- [ ] Review logs for any errors
- [ ] Check audit logs for anomalies

### Testing
- [ ] Run smoke tests
- [ ] Test with real customer traffic (sample)
- [ ] Verify billing calculations
- [ ] Test rate limiting
- [ ] Test multi-tenant isolation
- [ ] Test failover (if applicable)

### Issues & Fixes
- [ ] Document any issues encountered
- [ ] Apply fixes if needed
- [ ] Re-test after fixes
- [ ] Create post-mortems for any outages
- [ ] Update documentation

## Rollback Procedure

If critical issues found:

```bash
# Kubernetes rollback
kubectl rollout undo deployment/saas-agent-api -n saas-agent

# Docker rollback
docker stop saas-agent-api
docker run -d --name saas-agent-api-old your-registry/saas-agent:previous-tag

# Database rollback
# Restore from backup if schema changes were made
# Stripe: No action needed (immutable ledger)
```

## Monitoring Checklist (Ongoing)

### Daily
- [ ] Review error logs
- [ ] Check API latency
- [ ] Verify billing events processed
- [ ] Check Stripe webhook delivery

### Weekly
- [ ] Review performance metrics
- [ ] Check database size and growth
- [ ] Verify backup completion
- [ ] Review security logs

### Monthly
- [ ] Audit user access
- [ ] Review cost trends
- [ ] Update dependencies
- [ ] Performance analysis
- [ ] Capacity planning

## Success Criteria

Deployment is successful when:

✅ All health checks pass
✅ API responds in < 500ms
✅ Error rate < 0.1%
✅ All tests passing
✅ No security vulnerabilities
✅ Billing working correctly
✅ Monitoring alerts configured
✅ Runbooks documented

## Contact & Escalation

**On-Call Engineer**: [Name] [Phone] [Email]
**Engineering Manager**: [Name] [Phone] [Email]
**Incident Commander**: [Name] [Phone] [Email]

## Post-Deployment Sign-Off

- [ ] Technical Lead: _________________ Date: _______
- [ ] Product Manager: ________________ Date: _______
- [ ] Security Officer: ________________ Date: _______
- [ ] Operations: _____________________ Date: _______

---

**Deployment Date**: ______________
**Deployed By**: __________________
**Deployment Status**: ______________

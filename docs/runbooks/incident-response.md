# Incident Response Runbook

## Incident Classification

| Severity | Definition | Response Time | Escalation |
|----------|------------|---------------|------------|
| **SEV-1** | Service unavailable, data loss, security breach | 15 min | Page on-call, notify management |
| **SEV-2** | Major feature broken, performance degraded | 1 hour | Notify on-call, team lead |
| **SEV-3** | Minor feature issue, cosmetic bug | 4 hours | Assign to sprint |
| **SEV-4** | Enhancement, documentation | Next sprint | Backlog |

## Response Process

```mermaid
flowchart TD
    A[Alert/Report] --> B{Triage}
    B -->|SEV-1| C[Page On-Call]
    B -->|SEV-2| D[Notify Team]
    B -->|SEV-3/4| E[Create Ticket]
    C --> F[War Room]
    D --> F
    F --> G[Investigate]
    G --> H{Root Cause?}
    H -->|Yes| I[Fix & Deploy]
    H -->|No| J[Mitigate & Monitor]
    I --> K[Verify Fix]
    J --> K
    K --> L[Post-Incident Review]
    L --> M[Action Items]
```

## Communication Channels

| Channel | Purpose | Participants |
|---------|---------|--------------|
| `#incidents` | Real-time coordination | On-call, engineers |
| `#incidents-management` | Management updates | Leads, management |
| StatusPage | Customer communication | All |
| PagerDuty | Alerting | On-call rotation |

## Common Incidents & Procedures

### 1. API Unavailable (SEV-1)

**Symptoms:**
- Health checks failing
- 5xx errors > 5%
- Ingress returning 502/503

**Immediate Actions:**
```bash
# 1. Check pod status
kubectl get pods -n wa-prod -l app.kubernetes.io/component=api

# 2. Check logs
kubectl logs -n wa-prod -l app.kubernetes.io/component=api --tail=100 -f

# 3. Check dependencies
kubectl get pods -n wa-prod -l app.kubernetes.io/name=postgresql
kubectl get pods -n wa-prod -l app.kubernetes.io/name=redis

# 4. Quick restart if needed
kubectl rollout restart deployment/wa-api -n wa-prod
```

**Investigation:**
- Database connection pool exhaustion
- Memory/CPU limits hit
- Upstream dependency failure
- Bad deployment

### 2. Database Issues (SEV-1/2)

**Connection Exhaustion:**
```bash
# Check connections
kubectl exec -n wa-prod deploy/wa-postgres -- psql -U whatsapp -c "SELECT count(*) FROM pg_stat_activity;"

# Check for idle connections
kubectl exec -n wa-prod deploy/wa-postgres -- psql -U whatsapp -c "SELECT state, count(*) FROM pg_stat_activity GROUP BY state;"
```

**Slow Queries:**
```bash
# Enable pg_stat_statements
kubectl exec -n wa-prod deploy/wa-postgres -- psql -U whatsapp -c "
  SELECT query, calls, total_time, mean_time 
  FROM pg_stat_statements 
  ORDER BY mean_time DESC 
  LIMIT 20;
"
```

**Remediation:**
- Increase pool size in config
- Kill long-running queries
- Add missing indexes
- Scale read replicas

### 3. Ingestion Pipeline Failures (SEV-2)

**Symptoms:**
- Jobs stuck in RUNNING
- High failure rate
- Data freshness lag

**Investigation:**
```bash
# Check job status
kubectl exec -n wa-prod deploy/wa-api -- whatsapp-sync ingestion job-list --tenant <tenant-id>

# Check worker logs
kubectl logs -n wa-prod -l app.kubernetes.io/component=worker --tail=200

# Check queue depth
kubectl exec -n wa-prod deploy/wa-redis -- redis-cli LLEN celery
```

**Common Causes:**
- WhatsApp export format changes
- Media file corruption
- Memory OOM in workers
- Network timeout to object storage

**Remediation:**
- Restart stuck jobs: `whatsapp-sync ingestion job-cancel <job-id> && whatsapp-sync ingestion subscription-run <sub-id>`
- Increase worker memory limits
- Add retry logic for transient failures
- Alert on job duration > threshold

### 4. Search Degraded (SEV-2)

**Symptoms:**
- Search returning 500
- Slow search responses
- Missing recent data

**Investigation:**
```bash
# Check Meilisearch health
kubectl exec -n wa-prod deploy/wa-meilisearch -- curl -f http://localhost:7700/health

# Check index stats
kubectl exec -n wa-prod deploy/wa-api -- whatsapp-sync search index-stats --tenant <tenant-id>

# Check task queue
kubectl exec -n wa-prod deploy/wa-meilisearch -- curl http://localhost:7700/tasks
```

**Remediation:**
- Restart Meilisearch pod
- Reindex affected tenant
- Check disk space
- Verify API key permissions

### 5. Security Incident (SEV-1)

**Suspected Breach:**
1. **Immediate**: Isolate affected tenant (disable API keys, revoke sessions)
2. **Preserve**: Snapshot database, export audit logs
3. **Investigate**: Check audit logs for anomalous access patterns
4. **Rotate**: All secrets (JWT, encryption, DB passwords, API keys)
5. **Notify**: Legal, compliance, affected users (per GDPR/regulations)

**Key Audit Queries:**
```sql
-- Recent admin actions
SELECT * FROM audit.audit_log 
WHERE action IN ('DELETE', 'PERMISSION_CHANGE') 
AND created_at > NOW() - INTERVAL '24 hours';

-- Failed login attempts
SELECT * FROM audit.audit_log 
WHERE action = 'LOGIN' 
AND (metadata->>'success')::boolean = false
AND created_at > NOW() - INTERVAL '1 hour';

-- Data exports
SELECT * FROM audit.audit_log 
WHERE action = 'EXPORT' 
AND created_at > NOW() - INTERVAL '24 hours';
```

## Post-Incident Review

### Template
```markdown
# Incident Report: INC-YYYYMMDD-XXX

## Summary
- **Severity**: SEV-X
- **Duration**: XX minutes/hours
- **Impact**: X users/tenants affected
- **Root Cause**: Brief description

## Timeline
| Time (UTC) | Event |
|------------|-------|
| HH:MM | Alert fired |
| HH:MM | On-call acknowledged |
| HH:MM | Root cause identified |
| HH:MM | Fix deployed |
| HH:MM | Service restored |

## Root Cause Analysis
[5 Whys analysis]

## Action Items
| Item | Owner | Due Date | Status |
|------|-------|----------|--------|
| Fix root cause | @engineer | YYYY-MM-DD | ✅ Done |
| Add monitoring | @engineer | YYYY-MM-DD | 🔄 In Progress |
| Update runbook | @engineer | YYYY-MM-DD | ⏳ Pending |

## Lessons Learned
- What went well?
- What could be improved?
- What was lucky?
```

## Escalation Contacts

| Role | Name | Phone | Slack |
|------|------|-------|-------|
| Primary On-Call | [Name] | +1-XXX-XXX-XXXX | @oncall-primary |
| Secondary On-Call | [Name] | +1-XXX-XXX-XXXX | @oncall-secondary |
| Team Lead | [Name] | +1-XXX-XXX-XXXX | @team-lead |
| Engineering Manager | [Name] | +1-XXX-XXX-XXXX | @eng-manager |
| Security Team | [Team] | +1-XXX-XXX-XXXX | #security-team |

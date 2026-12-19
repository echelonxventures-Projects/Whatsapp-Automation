# Kubernetes Deployment Guide

## Prerequisites

- Kubernetes 1.28+
- Helm 3.12+
- cert-manager (for TLS)
- External Secrets Operator (for production secrets)
- Ingress controller (NGINX, Traefik, etc.)
- StorageClass for persistent volumes

## Quick Start

### Development
```bash
# Add Helm repo dependencies
helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm dependency update ./helm/whatsapp-automation

# Install development
helm install wa ./helm/whatsapp-automation \
  -f ./helm/whatsapp-automation/values-dev.yaml \
  -n wa-dev --create-namespace
```

### Staging
```bash
helm install wa ./helm/whatsapp-automation \
  -f ./helm/whatsapp-automation/values-staging.yaml \
  -n wa-staging --create-namespace
```

### Production
```bash
# Create secrets first (or use External Secrets Operator)
kubectl create secret generic wa-secrets \
  --from-literal=postgres-password=... \
  --from-literal=redis-password=... \
  --from-literal=minio-access-key=... \
  --from-literal=minio-secret-key=... \
  --from-literal=meilisearch-key=... \
  --from-literal=jwt-secret=... \
  --from-literal=encryption-key=... \
  -n wa-prod

helm install wa ./helm/whatsapp-automation \
  -f ./helm/whatsapp-automation/values-prod.yaml \
  -n wa-prod --create-namespace
```

## Configuration

### Values Files

| File | Purpose |
|------|---------|
| `values.yaml` | Base configuration |
| `values-dev.yaml` | Development overrides |
| `values-staging.yaml` | Staging overrides |
| `values-prod.yaml` | Production overrides |

### Key Configuration Options

```yaml
# Image configuration
image:
  repository: ghcr.io/echelonxventures-projects/whatsapp-automation
  tag: "latest"
  pullPolicy: IfNotPresent

# Replica counts
api:
  replicaCount: 3
worker:
  replicaCount: 2
scheduler:
  replicaCount: 1
dashboard:
  replicaCount: 2

# Resource limits
resources:
  api:
    limits:
      cpu: 1000m
      memory: 1Gi
    requests:
      cpu: 250m
      memory: 512Mi

# Autoscaling
autoscaling:
  api:
    enabled: true
    minReplicas: 3
    maxReplicas: 20
    targetCPUUtilization: 70
  worker:
    enabled: true
    minReplicas: 2
    maxReplicas: 10

# External services (production)
external:
  postgresql:
    enabled: true
    host: "postgres-prod.example.com"
    port: 5432
    database: "whatsapp_sync"
  redis:
    enabled: true
    host: "redis-prod.example.com"
    port: 6379
  minio:
    enabled: true
    endpoint: "https://minio.example.com"
    bucket: "whatsapp-media"

# Ingress
ingress:
  api:
    enabled: true
    className: "nginx"
    annotations:
      cert-manager.io/cluster-issuer: "letsencrypt-prod"
    hosts:
      - host: api.whatsapp-automation.example.com
        paths:
          - path: /
            pathType: Prefix
    tls:
      - secretName: api-tls
        hosts:
          - api.whatsapp-automation.example.com
  dashboard:
    enabled: true
    className: "nginx"
    annotations:
      cert-manager.io/cluster-issuer: "letsencrypt-prod"
    hosts:
      - host: app.whatsapp-automation.example.com
        paths:
          - path: /
            pathType: Prefix
    tls:
      - secretName: dashboard-tls
        hosts:
          - app.whatsapp-automation.example.com
```

## Post-Installation

### Verify Deployment
```bash
# Check pod status
kubectl get pods -n wa-prod -l app.kubernetes.io/name=whatsapp-automation

# Check services
kubectl get svc -n wa-prod

# Check ingress
kubectl get ingress -n wa-prod

# Run Helm tests
helm test wa -n wa-prod
```

### Initialize Database
```bash
# Run migrations (if not using init container)
kubectl exec -n wa-prod deploy/wa-api -- alembic upgrade head
```

### Create First Tenant (Superadmin)
```bash
kubectl exec -n wa-prod deploy/wa-api -- \
  whatsapp-sync init tenant --name "Acme Corp" --slug acme --admin-email admin@acme.com
```

## Upgrading

```bash
# Update dependencies
helm dependency update ./helm/whatsapp-automation

# Upgrade with values
helm upgrade wa ./helm/whatsapp-automation \
  -f ./helm/whatsapp-automation/values-prod.yaml \
  -n wa-prod \
  --wait --timeout 10m

# Rollback if needed
helm rollback wa -n wa-prod
```

## Monitoring

### Access Grafana
```bash
kubectl port-forward -n wa-prod svc/wa-grafana 3000:80
# Open http://localhost:3000 (admin/admin)
```

### Access Prometheus
```bash
kubectl port-forward -n wa-prod svc/wa-prometheus 9090:9090
```

### Access Jaeger
```bash
kubectl port-forward -n wa-prod svc/wa-jaeger 16686:16686
```

## Backup & Restore

### Scheduled Backups
The Helm chart includes a CronJob for automated backups:
```yaml
backup:
  enabled: true
  schedule: "0 2 * * *"  # Daily at 2 AM
  retentionDays: 30
  s3:
    bucket: "whatsapp-backups"
    region: "us-east-1"
```

### Manual Backup
```bash
kubectl create job --from=cronjob/wa-backup wa-backup-manual-$(date +%s) -n wa-prod
```

### Restore
```bash
# Restore database from backup
kubectl exec -n wa-prod deploy/wa-postgres -- pg_restore -d whatsapp_sync /backups/latest.dump
```

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| Pods stuck in Pending | Check PVC binding, StorageClass, node resources |
| ImagePullBackoff | Verify image registry credentials, image exists |
| CrashLoopBackoff | Check logs: `kubectl logs -n wa-prod <pod>` |
| Ingress 502 | Check service selectors, pod readiness probes |
| Database connection failed | Verify secret values, network policies |

### Useful Commands
```bash
# View logs
kubectl logs -n wa-prod -l app.kubernetes.io/component=api -f

# Exec into pod
kubectl exec -n wa-prod -it deploy/wa-api -- bash

# Port forward API
kubectl port-forward -n wa-prod svc/wa-api 8000:8000

# Check resource usage
kubectl top pods -n wa-prod

# Describe problematic pod
kubectl describe pod -n wa-prod <pod-name>
```

## Security Hardening

### Network Policies
The chart includes NetworkPolicies restricting traffic:
- API → PostgreSQL, Redis, MinIO, MeiliSearch
- Workers → PostgreSQL, Redis, MinIO, MeiliSearch
- Scheduler → PostgreSQL, Redis
- Dashboard → API only
- Ingress → API, Dashboard

### Pod Security
All pods run with:
- Non-root user (UID 1000)
- Read-only root filesystem
- Dropped capabilities (ALL)
- Seccomp profile (RuntimeDefault)
- PSA Restricted compliance

### Secrets Management
Production should use External Secrets Operator:
```yaml
externalSecrets:
  enabled: true
  backend: "aws-secretsmanager"  # or vault, gcp, azure
```

## Disaster Recovery

### RPO/RTO Targets
| Tier | RPO | RTO |
|------|-----|-----|
| Database | 1 hour | 30 minutes |
| Object Storage | 24 hours | 2 hours |
| Search Index | 24 hours | 1 hour (rebuild) |

### Recovery Procedures
1. **Database**: Point-in-time recovery from WAL + base backup
2. **Object Storage**: Cross-region replication
3. **Search**: Rebuild from database (automated via ingestion)
4. **Config**: GitOps - all config in Helm values

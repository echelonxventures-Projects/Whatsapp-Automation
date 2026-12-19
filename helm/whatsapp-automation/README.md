# WhatsApp Automation Platform Helm Chart

A production-ready Helm chart for deploying the WhatsApp Automation Platform on Kubernetes.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    WhatsApp Automation Platform                  │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │    API      │  │  Worker     │  │  Scheduler  │             │
│  │  (REST)     │  │  (Async)    │  │  (Cron)     │             │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘             │
│         │                │                │                    │
│         └────────────────┼────────────────┘                    │
│                          ▼                                    │
│  ┌─────────────────────────────────────────────────────────┐  │
│  │              Shared Infrastructure                       │  │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌──────────────┐  │  │
│  │  │PostgreSQL│ │  Redis  │ │  MinIO  │ │ MeiliSearch  │  │  │
│  │  └─────────┘ └─────────┘ └─────────┘ └──────────────┘  │  │
│  └─────────────────────────────────────────────────────────┘  │
│                          │                                    │
│         ┌────────────────┼────────────────┐                   │
│         ▼                ▼                ▼                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐           │
│  │ Prometheus  │  │   Grafana   │  │    Loki     │           │
│  └─────────────┘  └─────────────┘  └─────────────┘           │
└─────────────────────────────────────────────────────────────────┘
```

## Components

| Component | Description | Port |
|-----------|-------------|------|
| API Server | REST API for WhatsApp Business API | 8000 |
| Worker | Async task processing (messages, webhooks) | 8001 |
| Scheduler | Cron jobs, scheduled tasks | 8002 |
| Dashboard | Web UI for management | 3000 |
| PostgreSQL | Primary database | 5432 |
| Redis | Cache, queues, sessions | 6379 |
| MinIO | Object storage (media, backups) | 9000 |
| MeiliSearch | Full-text search | 7700 |
| Prometheus | Metrics collection | 9090 |
| Grafana | Visualization | 3000 |
| Loki | Log aggregation | 3100 |

## Prerequisites

- Kubernetes 1.25+
- Helm 3.10+
- cert-manager (for TLS)
- ingress-nginx (or compatible ingress controller)
- External Secrets Operator (for production secrets)
- StorageClass for persistent volumes

## Installation

### Add Repository

```bash
helm repo add whatsapp-automation https://charts.whatsapp-automation.com
helm repo update
```

### Development

```bash
# Install with development values
helm install whatsapp-automation whatsapp-automation/whatsapp-automation \
  -f values-dev.yaml \
  --namespace whatsapp-automation \
  --create-namespace

# Or install from local chart
helm install whatsapp-automation ./helm/whatsapp-automation \
  -f values-dev.yaml \
  --namespace whatsapp-automation \
  --create-namespace
```

### Staging

```bash
helm install whatsapp-automation whatsapp-automation/whatsapp-automation \
  -f values-staging.yaml \
  --namespace whatsapp-automation-staging \
  --create-namespace
```

### Production

```bash
# Create namespace first
kubectl create namespace whatsapp-automation-prod

# Install external secrets (required for production)
kubectl apply -f https://github.com/external-secrets/external-secrets/releases/download/v0.9.0/external-secrets.yaml

# Create secret store for your secret backend (AWS Secrets Manager, Vault, etc.)
kubectl apply -f prod-secret-store.yaml

# Install chart
helm install whatsapp-automation whatsapp-automation/whatsapp-automation \
  -f values-prod.yaml \
  --namespace whatsapp-automation-prod
```

## Configuration

### Values Files

| File | Purpose |
|------|---------|
| `values.yaml` | Default development configuration |
| `values-dev.yaml` | Development overrides (minimal resources, no autoscaling) |
| `values-staging.yaml` | Staging overrides (moderate resources, autoscaling enabled) |
| `values-prod.yaml` | Production overrides (high resources, external services, full security) |

### Key Configuration Options

#### Global Settings

```yaml
global:
  imageRegistry: ""           # Override image registry
  imagePullSecrets: []        # Pull secrets for private registries
  securityContext:            # Default pod security context
  resources:                  # Default resource limits/requests
  labels:                     # Default labels for all resources
  annotations:                # Default annotations for all resources
```

#### API Server

```yaml
api:
  enabled: true
  replicaCount: 3
  resources:
    limits:
      cpu: "2000m"
      memory: "2Gi"
    requests:
      cpu: "500m"
      memory: "512Mi"
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 20
  ingress:
    enabled: true
    className: nginx
    hosts:
      - host: api.example.com
        paths:
          - path: /
            pathType: Prefix
    tls:
      - secretName: api-tls
        hosts:
          - api.example.com
```

#### Workers

```yaml
worker:
  enabled: true
  replicaCount: 5
  autoscaling:
    enabled: true
    minReplicas: 5
    maxReplicas: 50
```

#### Database

```yaml
postgresql:
  enabled: true              # Set false for external DB
  auth:
    username: whatsapp
    password: ""             # Use existingSecret in production
    database: whatsapp_automation
```

#### External Services (Production)

For production, use managed services:

```yaml
postgresql:
  enabled: false
  external:
    host: "prod-db.cluster-xyz.us-east-1.rds.amazonaws.com"
    port: 5432
    existingSecret: "prod-postgres-secret"

redis:
  enabled: false
  external:
    host: "prod-redis.xyz.use1.cache.amazonaws.com"
    existingSecret: "prod-redis-secret"

minio:
  enabled: false
  external:
    endpoint: "https://s3.us-east-1.amazonaws.com"
    existingSecret: "prod-minio-secret"

meilisearch:
  enabled: false
  external:
    host: "prod-search.meilisearch.cloud"
    existingSecret: "prod-meilisearch-secret"
```

#### External Secrets (Production)

```yaml
externalSecrets:
  enabled: true
  secretStoreRef:
    name: prod-secret-store
    kind: ClusterSecretStore
  secrets:
    - name: whatsapp-automation-secrets
      data:
        - secretKey: database-url
          remoteRef:
            key: prod/whatsapp-automation/database-url
        # ... other secrets
```

### Image Configuration

```yaml
image:
  registry: ghcr.io
  repository: whatsapp-automation
  pullPolicy: IfNotPresent
  tag: "v1.0.0"
  pullSecrets:
    - name: ghcr-secret
```

Each component can override the image:

```yaml
api:
  image:
    repository: whatsapp-automation-api
    tag: "v1.0.0"
```

## Security

### Pod Security Standards

The chart follows [Pod Security Standards](https://kubernetes.io/docs/concepts/security/pod-security-standards/) **Restricted** profile:

- Non-root containers (`runAsNonRoot: true`)
- Read-only root filesystem (`readOnlyRootFilesystem: true`)
- Dropped capabilities (`drop: [ALL]`)
- Seccomp profile (`RuntimeDefault`)
- Specific user/group IDs (`runAsUser: 1000`, `runAsGroup: 1000`)

### Network Policies

Network policies are enabled by default to restrict traffic between components:

```yaml
api:
  networkPolicy:
    enabled: true
    ingress:
      - from:
          - namespaceSelector:
              matchLabels:
                name: ingress-nginx
```

### Secrets Management

**Development/Staging**: Kubernetes secrets created by the chart

**Production**: External Secrets Operator with:
- AWS Secrets Manager
- HashiCorp Vault
- Azure Key Vault
- Google Secret Manager

## Monitoring

### Service Monitors

Prometheus ServiceMonitors are created for all components:

```yaml
monitoring:
  serviceMonitor:
    enabled: true
    interval: 30s
    additionalLabels:
      release: prometheus
```

### Prometheus Rules

Alerting rules for critical metrics:

- High error rates
- Latency thresholds
- Resource exhaustion
- Queue backlogs
- Database connectivity

### Grafana Dashboards

Pre-configured dashboards for:
- API performance
- Worker queue health
- Database metrics
- Redis metrics
- System resources
- Business metrics (messages sent, delivery rates)

## Backup

Automated backups via CronJob:

```yaml
backup:
  enabled: true
  schedule: "0 2 * * *"
  retention:
    daily: 30
    weekly: 12
    monthly: 24
  destination:
    type: s3
    bucket: whatsapp-backups
    existingSecret: backup-secret
```

## Upgrading

```bash
# Upgrade with new values
helm upgrade whatsapp-automation whatsapp-automation/whatsapp-automation \
  -f values-prod.yaml \
  --namespace whatsapp-automation-prod

# Rollback if needed
helm rollback whatsapp-automation 1 --namespace whatsapp-automation-prod
```

## Uninstalling

```bash
# Uninstall chart
helm uninstall whatsapp-automation --namespace whatsapp-automation-prod

# Delete PVCs (WARNING: data loss)
kubectl delete pvc -n whatsapp-automation-prod -l app.kubernetes.io/instance=whatsapp-automation

# Delete namespace
kubectl delete namespace whatsapp-automation-prod
```

## Troubleshooting

### Check Pod Status

```bash
kubectl get pods -n whatsapp-automation-prod -l app.kubernetes.io/name=whatsapp-automation
```

### View Logs

```bash
# API logs
kubectl logs -n whatsapp-automation-prod -l app.kubernetes.io/name=whatsapp-automation-api -c api

# Worker logs
kubectl logs -n whatsapp-automation-prod -l app.kubernetes.io/name=whatsapp-automation-worker -c worker

# All containers in a pod
kubectl logs -n whatsapp-automation-prod <pod-name> --all-containers
```

### Debug Network Policies

```bash
kubectl get networkpolicies -n whatsapp-automation-prod
kubectl describe networkpolicy whatsapp-automation-api -n whatsapp-automation-prod
```

### Check Service Monitors

```bash
kubectl get servicemonitors -n whatsapp-automation-prod
kubectl describe servicemonitor whatsapp-automation-api -n whatsapp-automation-prod
```

## Development

### Local Development with Kind

```bash
# Create cluster
kind create cluster --name whatsapp-automation

# Load images
kind load docker-image whatsapp-automation-api:local --name whatsapp-automation
kind load docker-image whatsapp-automation-worker:local --name whatsapp-automation
kind load docker-image whatsapp-automation-dashboard:local --name whatsapp-automation

# Install chart
helm install whatsapp-automation ./helm/whatsapp-automation \
  -f values-dev.yaml \
  --namespace whatsapp-automation \
  --create-namespace
```

### Running Tests

```bash
# Run Helm tests
helm test whatsapp-automation --namespace whatsapp-automation

# Run specific test
kubectl run test-connection --rm -i --tty --image=whatsapp-automation-test:latest \
  --namespace whatsapp-automation --restart=Never -- /test.sh
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes
4. Run `helm lint ./helm/whatsapp-automation`
5. Run `helm template ./helm/whatsapp-automation -f values-dev.yaml` to verify
6. Submit a PR

## License

MIT License - see LICENSE file for details.

## Support

- Documentation: https://docs.whatsapp-automation.com
- Issues: https://github.com/whatsapp-automation/platform/issues
- Email: support@whatsapp-automation.com

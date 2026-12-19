# WhatsApp Automation Platform

**Production-grade, multi-tenant WhatsApp data platform** — Unified evolution of the simple-sync prototype with enterprise architecture principles.

## 🎯 Vision

Transform WhatsApp chat exports into a searchable, analyzable, secure data platform supporting:
- **Personal use**: Offline-first, zero-dependency sync & search
- **Professional teams**: Multi-source ingestion, collaboration, analytics
- **Enterprise**: Multi-tenancy, compliance, audit, SSO, scale

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      WhatsApp Automation                        │
├─────────────────────────────────────────────────────────────────┤
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │   Ingest     │  │   Core       │  │   API        │          │
│  │   Service    │──│   Domain     │──│   Gateway    │          │
│  │              │  │   Models     │  │              │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
│         │                │                │                      │
│  ┌──────▼──────┐  ┌──────▼──────┐  ┌──────▼──────┐              │
│  │  Connectors │  │  Storage    │  │  AuthZ/     │              │
│  │  (WA, TG,   │  │  (PostgreSQL│  │  Rate Limit │              │
│  │   Signal,   │  │  + SQLite   │  │  + Audit    │              │
│  │   Email)    │  │  + S3)      │  │              │              │
│  └─────────────┘  └─────────────┘  └─────────────┘              │
└─────────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- Docker & Docker Compose (for full stack)
- PostgreSQL 15+ (production) / SQLite (development)
- Node 18+ (for frontend development)

### Development Setup

```bash
# Clone and enter
git clone https://github.com/echelonxventures-Projects/Whatsapp-Automation.git
cd WhatsApp-Automation

# One-command setup (installs deps, starts DB, runs migrations)
make dev-setup

# Start all services
make dev-up

# Run tests
make test

# Access dashboard
open http://localhost:3000
```

### CLI Usage (Simple Sync Evolution)

```bash
# Initialize database
whatsapp-sync init

# Sync WhatsApp exports from ./exports/
whatsapp-sync sync

# View statistics
whatsapp-sync stats

# Search messages
whatsapp-sync search "meeting notes"

# Export to JSON
whatsapp-sync export -o backup.json
```

## 📁 Project Structure

```
WhatsApp-Automation/
├── .github/                    # GitHub Actions CI/CD
│   └── workflows/
├── docker/                     # Dockerfiles & compose files
│   ├── docker-compose.yml
│   ├── docker-compose.dev.yml
│   └── Dockerfile
├── docs/                       # Documentation
│   ├── architecture/
│   ├── api/
│   ├── deployment/
│   └── runbooks/
├── helm/                       # Kubernetes Helm charts
├── src/                        # Main source code
│   ├── whatsapp_sync/          # Core Python package
│   │   ├── cli/                # CLI commands
│   │   ├── config/             # Configuration management
│   │   ├── connectors/         # Source connectors (WA, Telegram, etc.)
│   │   ├── domain/             # Domain models & business logic
│   │   ├── ingestion/          # Ingestion pipeline
│   │   ├── api/                # FastAPI application
│   │   ├── security/           # Auth, encryption, audit
│   │   ├── storage/            # Database & object storage
│   │   ├── observability/      # Tracing, metrics, logging
│   │   └── utils/              # Shared utilities
│   └── dashboard/              # React frontend (separate package)
├── tests/                      # Test suites
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   ├── load/
│   └── chaos/
├── scripts/                    # Operational scripts
├── pyproject.toml              # Python project config
├── Makefile                    # Common tasks
├── .env.example                # Environment template
├── .gitignore
├── .pre-commit-config.yaml
└── LICENSE
```

## 🔧 Configuration

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
# Edit .env with your settings
```

Key settings:
- `DATABASE_URL` — PostgreSQL (prod) or SQLite (dev)
- `SECRET_KEY` — JWT signing key (generate with `openssl rand -hex 32`)
- `S3_ENDPOINT` — MinIO/S3 for media storage
- `OTEL_EXPORTER_OTLP_ENDPOINT` — Observability collector

## 🧪 Testing

```bash
# Unit tests
make test-unit

# Integration tests (requires running services)
make test-integration

# Contract tests
make test-contract

# Load tests
make test-load

# All tests
make test
```

## 📦 Deployment

### Docker Compose (Single Server)
```bash
docker compose -f docker/docker-compose.yml up -d
```

### Kubernetes (Helm)
```bash
helm install whatsapp-automation ./helm/whatsapp-automation \
  --namespace whatsapp-automation \
  --create-namespace \
  --values ./helm/whatsapp-automation/values-prod.yaml
```

## 🔐 Security

- **Encryption at rest**: AES-256-GCM for PII, TDE for database
- **Encryption in transit**: mTLS between services, TLS 1.3 for API
- **Authentication**: OAuth2/OIDC + JWT with short expiry
- **Authorization**: Row-level security, RBAC with tenant isolation
- **Secrets**: HashiCorp Vault or Kubernetes Secrets
- **Audit**: Immutable audit log for all data access
- **Compliance**: GDPR (export, delete, consent), SOC2-ready

## 📊 Observability

- **Traces**: OpenTelemetry → Jaeger/Tempo
- **Metrics**: Prometheus → Grafana (RED + USE dashboards)
- **Logs**: Structured JSON → Loki/Grafana
- **Alerting**: PrometheusRule + Alertmanager
- **SLOs**: Latency, availability, error rate, ingestion lag

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Run pre-commit checks (`make pre-commit`)
4. Commit with conventional commits (`feat: add amazing feature`)
5. Push and open a Pull Request

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

## 🙏 Acknowledgments

- Original `simple-sync` prototype for the offline-first concept
- UMIRP P21 specification for architectural inspiration
- WhatsApp export format reverse-engineering community

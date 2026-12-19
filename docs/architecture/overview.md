# System Architecture Overview

## High-Level Architecture

```mermaid
graph TB
    subgraph "Client Layer"
        CLI[CLI Tool]
        Dashboard[React Dashboard]
        API_Clients[API Clients]
    end
    
    subgraph "API Gateway"
        LB[Load Balancer / Ingress]
        API[FastAPI Application]
    end
    
    subgraph "Core Services"
        Auth[Auth Service]
        Ingestion[Ingestion Pipeline]
        Search[Search Service]
        Storage[Object Storage]
    end
    
    subgraph "Data Layer"
        PG[(PostgreSQL)]
        Redis[(Redis)]
        MinIO[(MinIO/S3)]
        Meili[(Meilisearch)]
    end
    
    subgraph "Observability"
        Jaeger[Jaeger/Tempo]
        Prometheus[Prometheus]
        Grafana[Grafana]
        Loki[Loki]
    end
    
    CLI --> LB
    Dashboard --> LB
    API_Clients --> LB
    LB --> API
    API --> Auth
    API --> Ingestion
    API --> Search
    API --> Storage
    Auth --> PG
    Auth --> Redis
    Ingestion --> PG
    Ingestion --> MinIO
    Ingestion --> Meili
    Search --> Meili
    Storage --> MinIO
    API --> PG
    API --> Redis
    API --> Jaeger
    API --> Prometheus
    API --> Loki
```

## Component Overview

| Component | Technology | Purpose |
|-----------|------------|---------|
| **API Server** | FastAPI + Uvicorn | REST API, WebSocket, SSE |
| **Worker** | Celery + Redis | Async task processing |
| **Scheduler** | Celery Beat | Periodic ingestion jobs |
| **Database** | PostgreSQL 16 | Primary data store, ACID |
| **Cache/Queue** | Redis 7 | Caching, sessions, task queue |
| **Object Storage** | MinIO / S3 | Media files, exports, backups |
| **Search** | Meilisearch | Full-text search, faceted search |
| **Tracing** | Jaeger | Distributed tracing |
| **Metrics** | Prometheus + Grafana | Monitoring, alerting |
| **Logging** | Loki + Grafana | Log aggregation |

## Data Flow

### 1. Ingestion Pipeline
```
WhatsApp Export → Parser → Validator → Deduplicator → Database → Search Index → Object Storage
                                    ↓
                              Audit Log
```

### 2. API Request Flow
```
Client → Ingress → Rate Limit → Auth → Tenant Resolution → Business Logic → Database → Response
                                            ↓
                                      Audit Log
```

### 3. Search Flow
```
Client → API → Meilisearch → Results → API → Client
```

## Multi-Tenancy Model

- **Schema-per-tenant**: Logical isolation via `tenant_id` column
- **Row-Level Security**: PostgreSQL RLS policies enforce isolation
- **Shared Infrastructure**: Single database, shared workers, isolated data
- **Tenant Context**: Resolved from JWT claims or API key

## Security Boundaries

```
┌─────────────────────────────────────────────────────────┐
│                    Internet                              │
└─────────────────────┬───────────────────────────────────┘
                      │ HTTPS/TLS 1.3
┌─────────────────────▼───────────────────────────────────┐
│                    Ingress (WAF)                         │
└─────────────────────┬───────────────────────────────────┘
                      │ mTLS
┌─────────────────────▼───────────────────────────────────┐
│                  API Gateway                             │
│  Rate Limit │ Auth │ Tenant Resolution │ Request Log    │
└─────────────────────┬───────────────────────────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
   ┌────────┐   ┌──────────┐   ┌────────┐
   │  API   │   │ Workers  │   │Scheduler│
   └────────┘   └──────────┘   └────────┘
        │             │             │
        └─────────────┼─────────────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
   ┌────────┐   ┌──────────┐   ┌────────┐
   │Postgres│   │  Redis   │   │ MinIO  │
   └────────┘   └──────────┘   └────────┘
```

## Scalability Considerations

| Component | Scaling Strategy |
|-----------|------------------|
| API | Horizontal (HPA), stateless |
| Workers | Horizontal (HPA), queue-based |
| Scheduler | Single replica (leader election) |
| PostgreSQL | Vertical + Read replicas |
| Redis | Cluster mode |
| MinIO | Distributed mode |
| Meilisearch | Horizontal (experimental) |

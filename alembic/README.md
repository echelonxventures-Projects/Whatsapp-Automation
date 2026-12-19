# Alembic Migrations for WhatsApp Automation Platform

This directory contains the database migration scripts for the WhatsApp Automation Platform using Alembic with SQLAlchemy 2.0 async support.

## Migration Files

| File | Description |
|------|-------------|
| `alembic.ini` | Alembic configuration |
| `env.py` | Migration environment with async support |
| `script.py.mako` | Migration script template |
| `versions/20240101_000000_initial_schema.py` | Initial schema with all 22 tables |
| `versions/20240102_000000_search_vectors_functions.py` | Full-text search vectors and utility functions |
| `versions/20240103_000000_rls_policies_roles.py` | Row Level Security policies and database roles |

## Prerequisites

- PostgreSQL 14+
- Python 3.11+
- `pgcrypto`, `pg_trgm`, `btree_gin`, `btree_gist`, `uuid-ossp` extensions

## Installation

```bash
# Install dependencies
pip install alembic sqlalchemy asyncpg psycopg2

# Or with project dependencies
pip install -e ".[db]"
```

## Configuration

### Environment Variables

Set the following environment variables:

```bash
# Required: Database connection URL
export DATABASE_URL="postgresql+asyncpg://user:password@host:5432/database"

# Optional: Override schema name (default: whatsapp)
export ALEMBIC_SCHEMA="whatsapp"
```

### alembic.ini

The `alembic.ini` file contains default configuration. Key settings:

- `sqlalchemy.url` - Default database URL (overridden by `DATABASE_URL`)
- `script_location` - Path to migration scripts
- `[whatsapp]` section - Platform-specific options

## Running Migrations

### Apply all migrations (upgrade to head)

```bash
# From project root
alembic upgrade head

# Or with explicit config
alembic -c alembic/alembic.ini upgrade head
```

### Create a new migration

```bash
# Auto-generate from model changes
alembic revision --autogenerate -m "description of changes"

# Create empty migration
alembic revision -m "description of changes"
```

### Downgrade migrations

```bash
# Downgrade one revision
alembic downgrade -1

# Downgrade to specific revision
alembic downgrade 20240101_000000

# Downgrade to base (remove all)
alembic downgrade base
```

### Check migration status

```bash
# Show current revision
alembic current

# Show migration history
alembic history

# Show pending migrations
alembic heads
```

## Migration Details

### 1. Initial Schema (`20240101_000000_initial_schema.py`)

Creates all 22 tables in the `whatsapp` schema:

**Core Tables (4):**
- `tenant` - Multi-tenancy boundary
- `user` - User accounts with OAuth2 support
- `api_key` - Programmatic API access
- `session` - JWT refresh token sessions

**Messaging Tables (5):**
- `contact` - Phone numbers/contacts
- `chat` - Conversations (individual, group, broadcast)
- `chat_participant` - Many-to-many chat ↔ contact
- `message` - Core message entity with search vector
- `media` - Media files (images, videos, documents, audio)

**Ingestion Pipeline Tables (3):**
- `connector` - Data source definitions
- `subscription` - Scheduled ingestion configurations
- `ingestion_job` - Individual execution runs

**Audit & Compliance (1):**
- `audit_log` - Immutable audit trail

**Features:**
- UUID primary keys with `gen_random_uuid()`
- Proper foreign keys with `CASCADE` deletes
- Composite indexes for query patterns
- Check constraints for data integrity
- Soft delete pattern (`deleted_at`, `is_deleted`)
- JSONB for flexible metadata
- All tables in `whatsapp` schema

### 2. Search Vectors & Functions (`20240102_000000_search_vectors_functions.py`)

Adds full-text search capabilities:

**Search Vectors:**
- `message.search_vector` - Message content search
- `contact.search_vector` - Contact name/phone search
- `chat.search_vector` - Chat name/description search

**Triggers:** Auto-update search vectors on insert/update

**Utility Functions:**
- `search_messages()` - Full-text message search with filters
- `search_contacts()` - Contact search
- `search_chats()` - Chat search
- `get_message_thread()` - Retrieve message reply chains
- `get_chat_stats()` - Aggregate chat statistics
- `get_contact_stats()` - Contact activity statistics
- `update_chat_counters()` - Auto-maintain message counts
- `update_updated_at_column()` - Auto-update timestamps

### 3. RLS Policies & Roles (`20240103_000000_rls_policies_roles.py`)

Implements multi-tenant isolation at the database level:

**Roles:**
- `app_user` - Application role with read/write access to current tenant
- `analytics_readonly` - Read-only access to all tenants for analytics

**Row Level Security:**
- Enabled on all tenant-isolated tables
- Policies use `current_setting('app.current_tenant_id')` for isolation
- `FORCE ROW LEVEL SECURITY` applies to table owners

**Helper Functions:**
- `set_tenant_context(tenant_id)` - Set current tenant
- `get_tenant_context()` - Get current tenant
- `clear_tenant_context()` - Clear tenant context
- `bypass_rls(tenant_id, query)` - Admin bypass for cross-tenant queries

**Special Policies:**
- `audit_log_immutable` - Prevents updates/deletes on audit log
- Soft delete protection - Prevents undeleting records

## Usage in Application

### Setting Tenant Context

```python
# In your database session middleware
async def set_tenant_context(session: AsyncSession, tenant_id: UUID):
    await session.execute(
        text("SELECT whatsapp.set_tenant_context(:tenant_id)"),
        {"tenant_id": tenant_id}
    )

# All subsequent queries automatically filtered by tenant
```

### Using Search Functions

```python
# Search messages
result = await session.execute(
    text("SELECT * FROM whatsapp.search_messages(:tenant_id, :query, :limit)"),
    {"tenant_id": tenant_id, "query": "hello world", "limit": 20}
)
messages = result.fetchall()

# Get chat statistics
result = await session.execute(
    text("SELECT * FROM whatsapp.get_chat_stats(:tenant_id, :chat_id)"),
    {"tenant_id": tenant_id, "chat_id": chat_id}
)
stats = result.fetchone()
```

## Troubleshooting

### Migration Fails with "Extension not found"

```sql
-- Run as superuser
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS btree_gin;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

### RLS Policies Blocking Queries

Ensure tenant context is set before queries:

```python
# In FastAPI dependency
async def get_db_with_tenant(
    tenant_id: UUID = Depends(get_current_tenant),
    session: AsyncSession = Depends(get_db)
):
    await set_tenant_context(session, tenant_id)
    return session
```

### Reset Migrations (Development Only)

```bash
# Drop all tables and re-run
alembic downgrade base
alembic upgrade head
```

## Best Practices

1. **Always test migrations** on a staging database first
2. **Use transactions** - Each migration runs in a transaction by default
3. **Keep migrations small** - One logical change per migration
4. **Write reversible migrations** - Implement both `upgrade()` and `downgrade()`
5. **Don't modify applied migrations** - Create new ones instead
6. **Use `op.execute()` for complex SQL** - Raw SQL for functions, triggers, policies
7. **Set `search_path` explicitly** - Always use `schema=SCHEMA` in operations

## Development Workflow

```bash
# 1. Make model changes in src/whatsapp_sync/domain/models.py
# 2. Generate migration
alembic revision --autogenerate -m "Add new field to Contact"

# 3. Review generated migration
cat alembic/versions/xxxxxxxx_xxxxxx_add_new_field_to_contact.py

# 4. Test locally
alembic upgrade head

# 5. Commit migration file
git add alembic/versions/xxxxxxxx_xxxxxx_add_new_field_to_contact.py
git commit -m "Add migration for new Contact field"
```

## CI/CD Integration

```yaml
# Example GitHub Actions step
- name: Run migrations
  run: |
    alembic upgrade head
  env:
    DATABASE_URL: ${{ secrets.DATABASE_URL }}
```

---

For questions or issues, refer to the [Alembic documentation](https://alembic.sqlalchemy.org/).
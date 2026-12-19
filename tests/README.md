# WhatsApp Automation Platform - Test Suite

This directory contains comprehensive tests for the WhatsApp Automation Platform.

## Directory Structure

```
tests/
├── conftest.py                 # Shared fixtures and configuration
├── README.md                   # This file
├── unit/                       # Unit tests
│   ├── test_config.py          # Settings validation, secret resolution
│   ├── test_encryption.py      # Encrypt/decrypt, field encryption
│   ├── test_auth.py            # Password hashing, JWT, API keys, token refresh
│   ├── test_rbac.py            # Permission checks, role hierarchy
│   ├── test_audit.py           # Audit log creation, queries
│   ├── test_models.py          # Model creation, relationships, constraints
│   ├── test_whatsapp_parser.py # Export parsing, edge cases, media detection
│   ├── test_ingestion_manager.py # Upsert logic, deduplication
│   ├── test_search.py          # Indexing, search queries, filters
│   └── test_storage.py         # Object storage (local/S3), presigned URLs
├── integration/                # Integration tests
│   ├── test_api_auth.py        # Login, register, API key, RBAC enforcement
│   ├── test_api_contacts.py    # CRUD, search, export
│   ├── test_api_chats.py       # CRUD, participants, archive/pin
│   ├── test_api_messages.py    # CRUD, search, reactions, replies
│   ├── test_api_media.py       # Upload, download, presigned URLs
│   ├── test_api_ingestion.py   # Connectors, subscriptions, jobs
│   ├── test_api_search.py      # Unified search, suggestions
│   ├── test_ingestion_pipeline.py # Full sync from export to DB
│   └── test_multi_tenant.py    # Tenant isolation, cross-tenant queries
├── contract/                   # Contract tests
│   └── test_openapi.py         # OpenAPI schema validation
└── fixtures/                   # Test data fixtures
    ├── sample_export.txt       # Sample WhatsApp chat export
    ├── sample_media/           # Test media files
    └── test_tenants.json       # Test tenant data
```

## Running Tests

### Prerequisites

Install test dependencies:

```bash
pip install -e ".[test]"
```

Or install directly:

```bash
pip install pytest pytest-asyncio pytest-mock httpx faker responses
```

### Running All Tests

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run with coverage
pytest --cov=whatsapp_sync --cov-report=html

# Run in parallel (requires pytest-xdist)
pytest -n auto
```

### Running Specific Test Suites

```bash
# Unit tests only
pytest tests/unit/

# Integration tests only
pytest tests/integration/

# Contract tests only
pytest tests/contract/

# Specific test file
pytest tests/unit/test_auth.py -v

# Specific test class
pytest tests/unit/test_auth.py::TestPasswordHashing -v

# Specific test
pytest tests/unit/test_auth.py::TestPasswordHashing::test_hash_password -v
```

### Running with Markers

```bash
# Run only unit tests
pytest -m unit

# Run only integration tests
pytest -m integration

# Run only contract tests
pytest -m contract

# Run benchmarks
pytest -m benchmark

# Skip slow tests
pytest -m "not slow"

# Skip external service tests
pytest -m "not external"
```

### Test Configuration

Tests use `TestSettings` from `conftest.py` which provides:
- In-memory SQLite database
- Local file storage
- Disabled external services (Meilisearch, Redis, etc.)
- Test encryption keys and secrets
- Feature flags disabled for unit tests

### Database

Tests use an in-memory SQLite database by default. For integration tests requiring PostgreSQL features, use Testcontainers:

```bash
# With PostgreSQL (requires Docker)
pytest tests/integration/ --postgresql
```

### External Services

Some integration tests require external services. Use Testcontainers or mock them:

```bash
# With Meilisearch (requires Docker)
pytest tests/integration/test_api_search.py --meilisearch

# With MinIO/S3 (requires Docker)
pytest tests/integration/test_api_media.py --minio
```

### Fixtures

Key fixtures available in `conftest.py`:

- `test_settings` - Test configuration
- `db_session` - Async database session (transactional, rolled back after each test)
- `factory` - TestDataFactory for creating test entities
- `async_client` - Unauthenticated HTTP client
- `authenticated_client` - Pre-authenticated client with JWT
- `api_key_client` - Client authenticated with API key
- `sample_whatsapp_export` - Sample chat export content
- `sample_media_files` - Dictionary of sample media files
- `mock_s3_storage` - Mocked S3 storage
- `mock_search_manager` - Mocked Meilisearch
- `mock_whatsapp_business_api` - Mocked WhatsApp Business API
- `mock_telegram_bot` - Mocked Telegram Bot
- `auth_manager` - AuthManager instance
- `encryption_manager` - EncryptionManager instance
- `policy_engine` - PolicyEngine instance
- `audit_logger` - AuditLogger instance

### Creating Test Data

Use the `factory` fixture to create test entities:

```python
async def test_example(factory, db_session):
    # Create tenant
    tenant = await factory.create_tenant(name="Test Tenant")

    # Create user
    user = await factory.create_user(tenant, email="test@example.com", role="tenant_admin")

    # Create contact
    contact = await factory.create_contact(tenant, name="John Doe")

    # Create chat
    chat = await factory.create_chat(tenant, participants=[contact])

    # Create message
    message = await factory.create_message(tenant, chat, sender=contact, text="Hello")

    # Create media
    media = await factory.create_media(tenant, filename="photo.jpg")

    await db_session.commit()
```

### Writing New Tests

1. **Unit tests**: Place in `tests/unit/test_<module>.py`
   - Test single functions/classes in isolation
   - Mock external dependencies
   - Fast execution (< 100ms per test)

2. **Integration tests**: Place in `tests/integration/test_api_<resource>.py`
   - Test API endpoints end-to-end
   - Use real database (in-memory SQLite)
   - Test authentication, RBAC, validation

3. **Contract tests**: Place in `tests/contract/test_<spec>.py`
   - Test OpenAPI schema compliance
   - Validate request/response schemas

4. **Fixtures**: Add to `tests/fixtures/` if reusable
   - Sample data files
   - JSON/YAML test data

### Benchmarks

Run benchmarks for critical paths:

```bash
# Parser benchmark
pytest tests/unit/test_whatsapp_parser.py::TestBenchmark -m benchmark

# Search benchmark
pytest tests/unit/test_search.py::TestBenchmark -m benchmark

# Full ingestion benchmark
pytest tests/integration/test_ingestion_pipeline.py::TestFullIngestionPipeline::test_full_pipeline_whatsapp_export -m benchmark
```

### CI/CD Integration

Tests are designed to run in CI/CD pipelines:

```yaml
# Example GitHub Actions
- name: Run tests
  run: |
    pip install -e ".[test]"
    pytest --cov=whatsapp_sync --cov-report=xml --junitxml=test-results.xml
```

### Debugging Tests

```bash
# Run with pdb on failure
pytest --pdb

# Run with more output
pytest -vvv --tb=long

# Run specific test with debug
pytest tests/unit/test_auth.py::TestAuthLogin::test_login_success -vvv --pdb
```

### Test Coverage Goals

Target coverage: **>80%**

Current coverage areas:
- ✅ Configuration & Settings
- ✅ Encryption/Decryption
- ✅ Authentication (JWT, API Keys, Passwords)
- ✅ RBAC (Permissions, Roles, Policies)
- ✅ Audit Logging
- ✅ Domain Models
- ✅ WhatsApp Export Parser
- ✅ Ingestion Manager
- ✅ Search (Meilisearch)
- ✅ Object Storage (Local/S3)
- ✅ API Endpoints (Auth, Contacts, Chats, Messages, Media, Ingestion, Search)
- ✅ Multi-tenancy
- ✅ OpenAPI Schema

### Common Issues

1. **Async test failures**: Ensure `@pytest.mark.asyncio` on async tests
2. **Database conflicts**: Each test gets fresh DB session (rolled back)
3. **Singleton pollution**: `reset_singletons` fixture clears globals between tests
4. **Missing mocks**: Check `conftest.py` for available mocks
5. **Import errors**: Ensure `whatsapp_sync` is installed (`pip install -e .`)

### Adding Test Dependencies

Add to `pyproject.toml` under `[project.optional-dependencies]`:

```toml
test = [
    "pytest>=7.4",
    "pytest-asyncio>=0.21",
    "pytest-mock>=3.12",
    "pytest-xdist>=3.3",
    "pytest-cov>=4.1",
    "httpx>=0.25",
    "faker>=20.0",
    "responses>=0.23",
    "jsonschema>=4.19",
    "pyyaml>=6.0",
]
```

Then install with `pip install -e ".[test]"`.
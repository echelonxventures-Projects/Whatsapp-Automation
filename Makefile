# WhatsApp Automation Platform - Makefile
# Common development and operational tasks

.PHONY: help dev-setup dev-up dev-down test test-unit test-integration test-contract test-load test-chaos lint format type-check pre-commit migrate migrate-create clean build push

# Default target
help:
	@echo "WhatsApp Automation Platform - Available Commands:"
	@echo ""
	@echo "Development:"
	@echo "  make dev-setup      - Complete development environment setup"
	@echo "  make dev-up         - Start all development services"
	@echo "  make dev-down       - Stop all development services"
	@echo "  make dev-logs       - View service logs"
	@echo "  make dev-shell      - Open shell in app container"
	@echo ""
	@echo "Database:"
	@echo "  make migrate        - Run database migrations"
	@echo "  make migrate-create - Create new migration (usage: make migrate-create MSG='add users table')"
	@echo "  make migrate-history - Show migration history"
	@echo "  make db-shell       - Open database shell"
	@echo "  make db-reset       - Reset database (DANGEROUS)"
	@echo ""
	@echo "Testing:"
	@echo "  make test           - Run all tests"
	@echo "  make test-unit      - Run unit tests only"
	@echo "  make test-integration - Run integration tests"
	@echo "  make test-contract  - Run contract tests"
	@echo "  make test-load      - Run load tests"
	@echo "  make test-chaos     - Run chaos experiments"
	@echo ""
	@echo "Code Quality:"
	@echo "  make lint           - Run all linters (ruff, mypy)"
	@echo "  make format         - Format code (ruff, black, isort)"
	@echo "  make type-check     - Run mypy type checking"
	@echo "  make pre-commit     - Run pre-commit hooks"
	@echo ""
	@echo "Build & Deploy:"
	@echo "  make build          - Build Docker images"
	@echo "  make push           - Push Docker images to registry"
	@echo "  make deploy-staging - Deploy to staging"
	@echo "  make deploy-prod    - Deploy to production"
	@echo ""
	@echo "Utilities:"
	@echo "  make clean          - Clean build artifacts and caches"
	@echo "  make generate-secret - Generate secure random secret"
	@echo "  make check-env      - Validate environment configuration"

# =============================================================================
# Development Environment
# =============================================================================

dev-setup: .env
	@echo "🔧 Setting up development environment..."
	docker compose -f docker/docker-compose.dev.yml build
	docker compose -f docker/docker-compose.dev.yml up -d postgres redis minio
	@echo "⏳ Waiting for services to be ready..."
	@sleep 5
	$(MAKE) migrate
	@echo "✅ Development environment ready!"
	@echo "Run 'make dev-up' to start the application"

.env: .env.example
	@cp .env.example .env
	@echo "📝 Created .env from .env.example - please review and customize"

dev-up: .env
	docker compose -f docker/docker-compose.dev.yml up -d
	@echo "🚀 All services started"
	@echo "  API: http://localhost:8000"
	@echo "  Docs: http://localhost:8000/docs"
	@echo "  Grafana: http://localhost:3000 (admin/admin)"
	@echo "  Jaeger: http://localhost:16686"
	@echo "  MinIO: http://localhost:9001 (minioadmin/minioadmin)"
	@echo "  Meilisearch: http://localhost:7700"

dev-down:
	docker compose -f docker/docker-compose.dev.yml down

dev-logs:
	docker compose -f docker/docker-compose.dev.yml logs -f

dev-shell:
	docker compose -f docker/docker-compose.dev.yml exec app bash

# =============================================================================
# Database Operations
# =============================================================================

migrate:
	@echo "🔄 Running database migrations..."
	docker compose -f docker/docker-compose.dev.yml exec -T app alembic upgrade head

migrate-create:
	@if [ -z "$(MSG)" ]; then echo "Usage: make migrate-create MSG='description'"; exit 1; fi
	@echo "📝 Creating migration: $(MSG)"
	docker compose -f docker/docker-compose.dev.yml exec -T app alembic revision --autogenerate -m "$(MSG)"

migrate-history:
	docker compose -f docker/docker-compose.dev.yml exec -T app alembic history

migrate-current:
	docker compose -f docker/docker-compose.dev.yml exec -T app alembic current

db-shell:
	docker compose -f docker/docker-compose.dev.yml exec -T postgres psql -U whatsapp -d whatsapp_sync

db-reset:
	@read -p "⚠️  This will destroy all data. Type 'yes' to confirm: " confirm && [ "$$confirm" = "yes" ] || exit 1
	docker compose -f docker/docker-compose.dev.yml down -v
	docker compose -f docker/docker-compose.dev.yml up -d postgres redis minio
	@sleep 5
	$(MAKE) migrate
	@echo "✅ Database reset complete"

# =============================================================================
# Testing
# =============================================================================

test: test-unit test-integration

test-unit:
	@echo "🧪 Running unit tests..."
	docker compose -f docker/docker-compose.dev.yml exec -T app pytest tests/unit -v --cov=src/whatsapp_sync --cov-report=term-missing

test-integration:
	@echo "🔗 Running integration tests..."
	docker compose -f docker/docker-compose.dev.yml exec -T app pytest tests/integration -v

test-contract:
	@echo "📋 Running contract tests..."
	docker compose -f docker/docker-compose.dev.yml exec -T app pytest tests/contract -v

test-load:
	@echo "⚡ Running load tests..."
	docker compose -f docker/docker-compose.dev.yml exec -T app locust -f tests/load/locustfile.py --headless -u 10 -r 2 -t 60s --host=http://localhost:8000

test-chaos:
	@echo "🌪️  Running chaos experiments..."
	@echo "Chaos experiments require Kubernetes - skipping in local dev"

# =============================================================================
# Code Quality
# =============================================================================

lint: format type-check
	@echo "🔍 Running linters..."
	docker compose -f docker/docker-compose.dev.yml exec -T app ruff check src/ tests/

format:
	@echo "✨ Formatting code..."
	docker compose -f docker/docker-compose.dev.yml exec -T app ruff format src/ tests/
	docker compose -f docker/docker-compose.dev.yml exec -T app ruff check --fix src/ tests/

type-check:
	@echo "🔬 Running type checks..."
	docker compose -f docker/docker-compose.dev.yml exec -T app mypy src/whatsapp_sync

pre-commit:
	@echo "🪝 Running pre-commit hooks..."
	docker compose -f docker/docker-compose.dev.yml exec -T app pre-commit run --all-files

# =============================================================================
# Build & Deploy
# =============================================================================

build:
	@echo "🏗️  Building Docker images..."
	docker compose -f docker/docker-compose.yml build

push:
	@echo "📤 Pushing Docker images..."
	docker compose -f docker/docker-compose.yml push

deploy-staging:
	@echo "🚀 Deploying to staging..."
	helm upgrade --install whatsapp-automation ./helm/whatsapp-automation \
		--namespace whatsapp-automation-staging \
		--create-namespace \
		--values ./helm/whatsapp-automation/values-staging.yaml \
		--wait --timeout 10m

deploy-prod:
	@echo "🚀 Deploying to production..."
	@read -p "⚠️  Deploy to PRODUCTION? Type 'yes' to confirm: " confirm && [ "$$confirm" = "yes" ] || exit 1
	helm upgrade --install whatsapp-automation ./helm/whatsapp-automation \
		--namespace whatsapp-automation \
		--create-namespace \
		--values ./helm/whatsapp-automation/values-prod.yaml \
		--wait --timeout 15m

# =============================================================================
# Utilities
# =============================================================================

clean:
	@echo "🧹 Cleaning build artifacts..."
	rm -rf build/ dist/ *.egg-info/
	rm -rf .pytest_cache/ .mypy_cache/ .ruff_cache/ .coverage htmlcov/
	rm -rf node_modules/ dist/ build/ (in dashboard if exists)
	docker compose -f docker/docker-compose.dev.yml down -v --remove-orphans 2>/dev/null || true
	docker system prune -f

generate-secret:
	@openssl rand -hex 32

check-env:
	@echo "🔍 Validating environment..."
	@docker compose -f docker/docker-compose.dev.yml config --quiet && echo "✅ docker-compose valid"
	@test -f .env && echo "✅ .env exists" || echo "❌ .env missing (run 'make dev-setup')"
	@grep -q "SECRET_KEY=your-super-secret-key" .env && echo "⚠️  SECRET_KEY not changed from default!" || echo "✅ SECRET_KEY customized"
	@grep -q "ENCRYPTION_KEY=your-encryption-key" .env && echo "⚠️  ENCRYPTION_KEY not changed from default!" || echo "✅ ENCRYPTION_KEY customized"

# =============================================================================
# CLI Shortcuts (run inside container)
# =============================================================================

sync:
	docker compose -f docker/docker-compose.dev.yml exec -T app whatsapp-sync sync

stats:
	docker compose -f docker/docker-compose.dev.yml exec -T app whatsapp-sync stats

search:
	@if [ -z "$(Q)" ]; then echo "Usage: make search Q='query'"; exit 1; fi
	docker compose -f docker/docker-compose.dev.yml exec -T app whatsapp-sync search "$(Q)"

export:
	@if [ -z "$(OUT)" ]; then echo "Usage: make export OUT=backup.json"; exit 1; fi
	docker compose -f docker/docker-compose.dev.yml exec -T app whatsapp-sync export -o "$(OUT)"

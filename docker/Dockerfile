# WhatsApp Automation Platform - Multi-stage Dockerfile
# Builds a minimal, secure production image

# =============================================================================
# Base Stage - Common dependencies
# =============================================================================
FROM python:3.12-slim AS base

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r appgroup && useradd -r -g appgroup -d /app -s /bin/bash appuser

# Set working directory
WORKDIR /app

# Set Python environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=random \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# =============================================================================
# Builder Stage - Install dependencies
# =============================================================================
FROM base AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir --prefix=/install \
    --config-settings editable_mode=compat \
    -e ".[dev]"

# =============================================================================
# Development Stage - Full development environment
# =============================================================================
FROM base AS development

# Install development dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    vim \
    postgresql-client \
    redis-tools \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy source code
COPY --chown=appuser:appgroup src/ ./src/
COPY --chown=appuser:appgroup tests/ ./tests/
COPY --chown=appuser:appgroup pyproject.toml ./
COPY --chown=appuser:appgroup Makefile ./
COPY --chown=appuser:appgroup .pre-commit-config.yaml ./
COPY --chown=appuser:appgroup .markdownlint.json ./

# Install package in development mode
RUN pip install --no-cache-dir -e ".[dev]"

# Install pre-commit hooks
RUN pre-commit install

# Switch to non-root user
USER appuser

# Default command
CMD ["bash"]

# =============================================================================
# Production Stage - Minimal runtime image
# =============================================================================
FROM base AS production

# Copy only runtime dependencies from builder
COPY --from=builder /install /usr/local

# Copy only production source code
COPY --chown=appuser:appgroup src/whatsapp_sync ./src/whatsapp_sync
COPY --chown=appuser:appgroup pyproject.toml ./

# Install package in production mode
RUN pip install --no-cache-dir -e . --no-deps

# Create necessary directories
RUN mkdir -p /app/data /app/logs /app/media && chown -R appuser:appgroup /app

# Switch to non-root user
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Expose port
EXPOSE 8000

# Default command
CMD ["uvicorn", "whatsapp_sync.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]

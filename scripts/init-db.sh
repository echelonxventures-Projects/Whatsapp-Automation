#!/bin/bash
# Database initialization script for PostgreSQL
# Runs on first container startup

set -e

echo "🔧 Initializing database extensions..."

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    -- Enable required extensions
    CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
    CREATE EXTENSION IF NOT EXISTS "pgcrypto";
    CREATE EXTENSION IF NOT EXISTS "pg_trgm";
    CREATE EXTENSION IF NOT EXISTS "btree_gin";
    CREATE EXTENSION IF NOT EXISTS "btree_gist";
    
    -- Create schemas
    CREATE SCHEMA IF NOT EXISTS whatsapp;
    CREATE SCHEMA IF NOT EXISTS audit;
    CREATE SCHEMA IF NOT EXISTS analytics;
    
    -- Set search path
    ALTER DATABASE "$POSTGRES_DB" SET search_path TO whatsapp, audit, analytics, public;
    
    -- Create read-only role for analytics
    CREATE ROLE analytics_readonly;
    GRANT USAGE ON SCHEMA whatsapp TO analytics_readonly;
    GRANT USAGE ON SCHEMA analytics TO analytics_readonly;
    GRANT SELECT ON ALL TABLES IN SCHEMA whatsapp TO analytics_readonly;
    GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO analytics_readonly;
    ALTER DEFAULT PRIVILEGES IN SCHEMA whatsapp GRANT SELECT ON TABLES TO analytics_readonly;
    ALTER DEFAULT PRIVILEGES IN SCHEMA analytics GRANT SELECT ON TABLES TO analytics_readonly;
    
    -- Create app role with limited privileges
    CREATE ROLE app_user WITH LOGIN PASSWORD 'whatsapp';
    GRANT USAGE ON SCHEMA whatsapp TO app_user;
    GRANT USAGE ON SCHEMA audit TO app_user;
    GRANT CREATE ON SCHEMA whatsapp TO app_user;
    GRANT CREATE ON SCHEMA audit TO app_user;
    
    -- Enable row level security by default
    ALTER DATABASE "$POSTGRES_DB" SET row_security = on;
    
    echo "✅ Database initialized successfully"
EOSQL

"""
Alembic Migration Environment for WhatsApp Automation Platform

Supports SQLAlchemy 2.0 async with asyncpg driver.
"""
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from alembic import context

# Add the project root to Python path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import models for autogenerate support
from src.whatsapp_sync.domain.models import Base  # noqa: E402

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Get configuration from environment
def get_database_url() -> str:
    """Get database URL from environment or config."""
    url = os.getenv("DATABASE_URL")
    if url:
        # Convert sync URL to async if needed
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql+psycopg://"):
            url = url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
        return url

    # Fallback to config file
    return config.get_main_option("sqlalchemy.url")


def get_schema_name() -> str:
    """Get target schema name from config."""
    return config.get_section_option("whatsapp", "schema", "whatsapp")


# Set target metadata for autogenerate
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=get_schema_name(),
        include_schemas=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations with a synchronous connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=get_schema_name(),
        include_schemas=True,
        compare_type=True,
        compare_server_default=True,
        render_as_batch=False,
    )

    with context.begin_transaction():
        # Create schema if it doesn't exist
        schema_name = get_schema_name()
        connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"))
        connection.execute(text(f"SET search_path TO {schema_name}, public"))

        # Enable required extensions
        extensions = config.get_section_option("whatsapp", "extensions", "pgcrypto, pg_trgm, btree_gin, btree_gist, uuid-ossp")
        for ext in extensions.split(","):
            ext = ext.strip()
            if ext:
                connection.execute(text(f'CREATE EXTENSION IF NOT EXISTS "{ext}"'))

        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations in 'online' mode with async engine."""
    connectable = create_async_engine(
        get_database_url(),
        poolclass=pool.NullPool,
        future=True,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    import asyncio
    asyncio.run(run_migrations_online())
"""
Database management with SQLAlchemy 2.0 async support
"""

import contextlib
from typing import AsyncGenerator, Optional

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Base


class DatabaseManager:
    """Manages database connections and sessions"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._engine: Optional[AsyncEngine] = None
        self._session_factory: Optional[async_sessionmaker[AsyncSession]] = None
    
    @property
    def engine(self) -> AsyncEngine:
        if self._engine is None:
            self._engine = self._create_engine()
        return self._engine
    
    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is None:
            self._session_factory = async_sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
            )
        return self._session_factory
    
    def _create_engine(self) -> AsyncEngine:
        """Create async engine with appropriate configuration"""
        connect_args = {}
        
        # SQLite specific settings
        if self.settings.database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        else:
            # PostgreSQL settings
            connect_args.update({
                "server_settings": {
                    "application_name": "whatsapp-automation",
                    "jit": "off",
                },
                "command_timeout": 60,
            })
        
        engine = create_async_engine(
            self.settings.database_url,
            pool_size=self.settings.db_pool_size if not self.settings.database_url.startswith("sqlite") else 0,
            max_overflow=self.settings.db_max_overflow if not self.settings.database_url.startswith("sqlite") else 0,
            pool_timeout=self.settings.db_pool_timeout,
            pool_recycle=self.settings.db_pool_recycle,
            pool_pre_ping=True,
            poolclass=NullPool if self.settings.database_url.startswith("sqlite") else None,
            connect_args=connect_args,
            echo=self.settings.app_debug,
            echo_pool=self.settings.app_debug,
        )
        
        # Add event listeners
        @event.listens_for(engine.sync_engine, "connect")
        def set_search_path(dbapi_connection, connection_record):
            if not self.settings.database_url.startswith("sqlite"):
                cursor = dbapi_connection.cursor()
                cursor.execute("SET search_path TO whatsapp, audit, analytics, public")
                cursor.close()
        
        return engine
    
    async def create_all(self) -> None:
        """Create all tables (development only)"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    
    async def drop_all(self) -> None:
        """Drop all tables (development only)"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
    
    async def close(self) -> None:
        """Close engine connections"""
        if self._engine:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
    
    @contextlib.asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a database session with automatic cleanup"""
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()
    
    @contextlib.asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a database session with explicit transaction control"""
        async with self.session_factory() as session:
            async with session.begin():
                try:
                    yield session
                except Exception:
                    await session.rollback()
                    raise


# Global instance
_database_manager: Optional[DatabaseManager] = None


def get_database_manager() -> DatabaseManager:
    """Get global database manager instance"""
    global _database_manager
    if _database_manager is None:
        _database_manager = DatabaseManager()
    return _database_manager


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency for database session"""
    async with get_database_manager().session() as session:
        yield session


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Alternative dependency name"""
    async with get_database_manager().session() as session:
        yield session


# Health check
async def check_database_health() -> bool:
    """Check database connectivity"""
    try:
        manager = get_database_manager()
        async with manager.session() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False

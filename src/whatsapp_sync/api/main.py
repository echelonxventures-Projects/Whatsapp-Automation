"""
FastAPI Application Factory
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from whatsapp_sync.config import get_settings
from whatsapp_sync.api.routes import router as api_router
from whatsapp_sync.api.middleware import (
    RequestLoggingMiddleware,
    RateLimitMiddleware,
    TenantResolutionMiddleware,
    CorrelationIdMiddleware,
)
from whatsapp_sync.observability import setup_tracing, setup_metrics, setup_logging
from whatsapp_sync.storage.database import get_database_manager, check_database_health
from whatsapp_sync.storage.object_storage import get_object_storage
from whatsapp_sync.storage.search import get_search_manager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager"""
    settings = get_settings()
    
    # Startup
    setup_logging()
    setup_tracing(app)
    setup_metrics(app)
    
    # Initialize database
    db = get_database_manager()
    # In production, run migrations instead of create_all
    if settings.app_env == "development":
        await db.create_all()
    
    # Initialize storage
    get_object_storage()
    
    # Initialize search
    search = get_search_manager()
    await search.initialize_indexes()
    
    yield
    
    # Shutdown
    await db.close()


def create_app() -> FastAPI:
    """Create FastAPI application"""
    settings = get_settings()
    
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="WhatsApp Automation Platform API",
        docs_url="/docs" if settings.app_debug else None,
        redoc_url="/redoc" if settings.app_debug else None,
        openapi_url="/openapi.json" if settings.app_debug else None,
        lifespan=lifespan,
    )
    
    # Middleware (order matters - last added runs first)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.app_debug else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(TenantResolutionMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    
    if settings.enable_rate_limiting:
        app.add_middleware(RateLimitMiddleware)
    
    # Exception handlers
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        from whatsapp_sync.observability import get_logger
        logger = get_logger(__name__)
        logger.error("unhandled_exception", error=str(exc), path=request.url.path)
        
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error" if not settings.app_debug else str(exc)},
        )
    
    # Health check
    @app.get("/health", include_in_schema=False)
    async def health_check():
        db_healthy = await check_database_health()
        return {
            "status": "healthy" if db_healthy else "degraded",
            "database": "connected" if db_healthy else "disconnected",
            "version": "0.1.0",
        }
    
    @app.get("/ready", include_in_schema=False)
    async def readiness_check():
        db_healthy = await check_database_health()
        if not db_healthy:
            return Response(status_code=503)
        return {"status": "ready"}
    
    # Include API routes
    app.include_router(api_router, prefix="/api/v1")
    
    return app

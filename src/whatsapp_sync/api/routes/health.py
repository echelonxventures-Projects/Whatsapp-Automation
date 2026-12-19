"""
Health check routes - Detailed health checks for all dependencies
"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import ErrorResponse
from whatsapp_sync.storage.database import get_async_session, check_database_health
from whatsapp_sync.storage.object_storage import get_object_storage
from whatsapp_sync.storage.search import get_search_manager

router = APIRouter()

# =============================================================================
# Health Check Routes
# =============================================================================

@router.get(
    "/",
    summary="Basic health check",
    description="Basic health check endpoint",
    responses={
        200: {"description": "Service is healthy"},
        503: {"description": "Service is unhealthy"},
    },
)
async def basic_health():
    """Basic health check"""
    return {
        "status": "healthy",
        "service": "whatsapp-automation-api",
        "version": "0.1.0",
    }


@router.get(
    "/detailed",
    summary="Detailed health check",
    description="Comprehensive health check for all dependencies",
    responses={
        200: {"description": "All dependencies healthy"},
        503: {"description": "One or more dependencies unhealthy"},
    },
)
async def detailed_health(request: Request):
    """Detailed health check for all dependencies"""
    checks = {}
    overall_healthy = True
    
    # Database check
    try:
        db_healthy = await check_database_health()
        checks["database"] = {
            "status": "healthy" if db_healthy else "unhealthy",
            "details": "Connection successful" if db_healthy else "Connection failed",
        }
        if not db_healthy:
            overall_healthy = False
    except Exception as e:
        checks["database"] = {
            "status": "unhealthy",
            "details": f"Error: {str(e)}",
        }
        overall_healthy = False
    
    # Object storage check
    try:
        storage = get_object_storage()
        # Try to access bucket
        await storage.storage.object_exists("health-check")
        checks["object_storage"] = {
            "status": "healthy",
            "details": "Storage accessible",
            "type": storage.settings.storage_type,
        }
    except Exception as e:
        checks["object_storage"] = {
            "status": "unhealthy",
            "details": f"Error: {str(e)}",
        }
        overall_healthy = False
    
    # Search check
    try:
        search = get_search_manager()
        search_healthy = await search.health_check()
        checks["search"] = {
            "status": "healthy" if search_healthy else "unhealthy",
            "details": "Meilisearch accessible" if search_healthy else "Meilisearch unavailable",
        }
        if not search_healthy:
            overall_healthy = False
    except Exception as e:
        checks["search"] = {
            "status": "unhealthy",
            "details": f"Error: {str(e)}",
        }
        overall_healthy = False
    
    # Redis check (if configured)
    try:
        from whatsapp_sync.config import get_settings
        settings = get_settings()
        if settings.redis_url:
            import redis.asyncio as redis
            r = redis.from_url(settings.redis_url)
            await r.ping()
            await r.close()
            checks["redis"] = {
                "status": "healthy",
                "details": "Redis accessible",
            }
        else:
            checks["redis"] = {
                "status": "not_configured",
                "details": "Redis not configured",
            }
    except Exception as e:
        checks["redis"] = {
            "status": "unhealthy",
            "details": f"Error: {str(e)}",
        }
        overall_healthy = False
    
    # Overall status
    status_code = 200 if overall_healthy else 503
    
    return {
        "status": "healthy" if overall_healthy else "degraded",
        "checks": checks,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get(
    "/ready",
    summary="Readiness check",
    description="Kubernetes readiness probe endpoint",
    responses={
        200: {"description": "Service is ready"},
        503: {"description": "Service is not ready"},
    },
)
async def readiness_check():
    """Readiness check for Kubernetes"""
    db_healthy = await check_database_health()
    
    if not db_healthy:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database not ready",
        )
    
    return {"status": "ready"}


@router.get(
    "/live",
    summary="Liveness check",
    description="Kubernetes liveness probe endpoint",
    responses={
        200: {"description": "Service is alive"},
    },
)
async def liveness_check():
    """Liveness check for Kubernetes"""
    return {"status": "alive"}


@router.get(
    "/dependencies",
    summary="Dependency versions",
    description="Get versions of all dependencies",
    responses={
        200: {"description": "Dependency versions"},
    },
)
async def dependency_versions():
    """Get dependency versions"""
    import sys
    import fastapi
    import sqlalchemy
    import pydantic
    import meilisearch
    import boto3
    
    return {
        "python": sys.version,
        "fastapi": fastapi.__version__,
        "sqlalchemy": sqlalchemy.__version__,
        "pydantic": pydantic.__version__,
        "meilisearch": meilisearch.__version__,
        "boto3": boto3.__version__,
    }


from datetime import datetime, timezone

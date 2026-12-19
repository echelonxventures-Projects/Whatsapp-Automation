"""
Audit log routes - Query audit logs (admin only)
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    AuditLogResponse,
    ErrorResponse,
    PaginatedResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import AuditLog, AuditAction
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission, require_role

router = APIRouter()

# =============================================================================
# Audit Log Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[AuditLogResponse],
    summary="List audit logs",
    description="Query audit logs with filtering and pagination (admin only)",
    responses={
        200: {"description": "List of audit log entries"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (admin required)"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def list_audit_logs(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user_id: Optional[uuid.UUID] = None,
    action: Optional[AuditAction] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[uuid.UUID] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    correlation_id: Optional[uuid.UUID] = None,
    sort: str = Query("created_at:desc", pattern="^created_at:(asc|desc)$"),
):
    """List audit logs with filtering"""
    query = select(AuditLog).where(
        AuditLog.tenant_id == request.state.tenant_id,
    )
    
    # Filters
    if user_id:
        query = query.where(AuditLog.user_id == user_id)
    if action:
        query = query.where(AuditLog.action == action)
    if resource_type:
        query = query.where(AuditLog.resource_type == resource_type)
    if resource_id:
        query = query.where(AuditLog.resource_id == resource_id)
    if date_from:
        query = query.where(AuditLog.created_at >= date_from)
    if date_to:
        query = query.where(AuditLog.created_at <= date_to)
    if correlation_id:
        query = query.where(AuditLog.correlation_id == correlation_id)
    
    # Sorting
    sort_field, sort_dir = sort.split(":")
    sort_column = getattr(AuditLog, sort_field, AuditLog.created_at)
    if sort_dir == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())
    
    # Total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    # Pagination
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    logs = result.scalars().all()
    
    return PaginatedResponse(
        items=[AuditLogResponse.model_validate(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.get(
    "/{audit_id}",
    response_model=AuditLogResponse,
    summary="Get audit log entry",
    description="Get a specific audit log entry by ID (admin only)",
    responses={
        200: {"description": "Audit log details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (admin required)"},
        404: {"model": ErrorResponse, "description": "Audit log not found"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def get_audit_log(
    request: Request,
    audit_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get audit log by ID"""
    result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.id == audit_id,
            AuditLog.tenant_id == request.state.tenant_id,
        )
    )
    log = result.scalar_one_or_none()
    
    if not log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audit log not found",
        )
    
    return AuditLogResponse.model_validate(log)


@router.get(
    "/resource/{resource_type}/{resource_id}",
    response_model=List[AuditLogResponse],
    summary="Get audit trail for resource",
    description="Get complete audit trail for a specific resource (admin only)",
    responses={
        200: {"description": "Audit trail for resource"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (admin required)"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def get_resource_audit_trail(
    request: Request,
    resource_type: str,
    resource_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(100, ge=1, le=500),
):
    """Get audit trail for a specific resource"""
    result = await db_session.execute(
        select(AuditLog).where(
            AuditLog.tenant_id == request.state.tenant_id,
            AuditLog.resource_type == resource_type,
            AuditLog.resource_id == resource_id,
        ).order_by(AuditLog.created_at.desc()).limit(limit)
    )
    logs = result.scalars().all()
    
    return [AuditLogResponse.model_validate(log) for log in logs]


@router.get(
    "/user/{user_id}",
    response_model=PaginatedResponse[AuditLogResponse],
    summary="Get audit logs for user",
    description="Get audit logs for a specific user (admin only)",
    responses={
        200: {"description": "User audit logs"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (admin required)"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def get_user_audit_logs(
    request: Request,
    user_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
):
    """Get audit logs for a specific user"""
    query = select(AuditLog).where(
        AuditLog.tenant_id == request.state.tenant_id,
        AuditLog.user_id == user_id,
    )
    
    if date_from:
        query = query.where(AuditLog.created_at >= date_from)
    if date_to:
        query = query.where(AuditLog.created_at <= date_to)
    
    query = query.order_by(AuditLog.created_at.desc())
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    logs = result.scalars().all()
    
    return PaginatedResponse(
        items=[AuditLogResponse.model_validate(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.get(
    "/stats/summary",
    summary="Get audit log summary statistics",
    description="Get summary statistics for audit logs (admin only)",
    responses={
        200: {"description": "Audit log summary"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (admin required)"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def get_audit_summary(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    days: int = Query(30, ge=1, le=365),
):
    """Get audit log summary statistics"""
    tenant_id = request.state.tenant_id
    since = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Total logs
    total = await db_session.scalar(
        select(func.count(AuditLog.id)).where(
            AuditLog.tenant_id == tenant_id,
            AuditLog.created_at >= since,
        )
    )
    
    # By action
    action_stats = await db_session.execute(
        select(
            AuditLog.action,
            func.count(AuditLog.id).label("count")
        ).where(
            AuditLog.tenant_id == tenant_id,
            AuditLog.created_at >= since,
        ).group_by(AuditLog.action)
    )
    
    # By resource type
    resource_stats = await db_session.execute(
        select(
            AuditLog.resource_type,
            func.count(AuditLog.id).label("count")
        ).where(
            AuditLog.tenant_id == tenant_id,
            AuditLog.created_at >= since,
        ).group_by(AuditLog.resource_type)
    )
    
    # By user
    user_stats = await db_session.execute(
        select(
            AuditLog.user_id,
            func.count(AuditLog.id).label("count")
        ).where(
            AuditLog.tenant_id == tenant_id,
            AuditLog.created_at >= since,
            AuditLog.user_id.is_not(None),
        ).group_by(AuditLog.user_id).order_by(func.count(AuditLog.id).desc()).limit(10)
    )
    
    # By status code (for API calls)
    status_stats = await db_session.execute(
        select(
            AuditLog.status_code,
            func.count(AuditLog.id).label("count")
        ).where(
            AuditLog.tenant_id == tenant_id,
            AuditLog.created_at >= since,
            AuditLog.status_code.is_not(None),
        ).group_by(AuditLog.status_code).order_by(func.count(AuditLog.id).desc()).limit(10)
    )
    
    return {
        "period_days": days,
        "total_logs": total or 0,
        "by_action": [
            {"action": row.action.value, "count": row.count}
            for row in action_stats
        ],
        "by_resource_type": [
            {"resource_type": row.resource_type, "count": row.count}
            for row in resource_stats
        ],
        "top_users": [
            {"user_id": str(row.user_id), "count": row.count}
            for row in user_stats
        ],
        "by_status_code": [
            {"status_code": row.status_code, "count": row.count}
            for row in status_stats
        ],
    }


# Import timedelta at top
from datetime import timedelta

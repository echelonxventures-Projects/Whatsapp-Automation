"""
Ingestion pipeline routes - Connector CRUD, Subscription CRUD, Job management, Manual trigger
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from whatsapp_sync.api.schemas import (
    ConnectorResponse,
    ErrorResponse,
    IngestionJobResponse,
    PaginatedResponse,
    SubscriptionCreate,
    SubscriptionResponse,
    SubscriptionUpdate,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Connector, ConnectorType, IngestionJob, IngestionStatus, Subscription, SubscriptionStatus
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission, require_role

router = APIRouter()

# =============================================================================
# Connector Routes
# =============================================================================

@router.get(
    "/connectors",
    response_model=PaginatedResponse[ConnectorResponse],
    summary="List connectors",
    description="List available connectors for the tenant",
    responses={
        200: {"description": "List of connectors"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def list_connectors(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    connector_type: Optional[ConnectorType] = None,
    is_active: Optional[bool] = None,
):
    """List connectors"""
    query = select(Connector).where(
        Connector.tenant_id == request.state.tenant_id,
        Connector.is_deleted == False,
    )
    
    if connector_type:
        query = query.where(Connector.connector_type == connector_type)
    if is_active is not None:
        query = query.where(Connector.is_active == is_active)
    
    query = query.order_by(Connector.is_builtin.desc(), Connector.name)
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    connectors = result.scalars().all()
    
    return PaginatedResponse(
        items=[ConnectorResponse.model_validate(c) for c in connectors],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.get(
    "/connectors/{connector_id}",
    response_model=ConnectorResponse,
    summary="Get connector",
    description="Get connector details by ID",
    responses={
        200: {"description": "Connector details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Connector not found"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def get_connector(
    request: Request,
    connector_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get connector by ID"""
    result = await db_session.execute(
        select(Connector).where(
            Connector.id == connector_id,
            Connector.tenant_id == request.state.tenant_id,
            Connector.is_deleted == False,
        )
    )
    connector = result.scalar_one_or_none()
    
    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )
    
    return ConnectorResponse.model_validate(connector)


# =============================================================================
# Subscription Routes
# =============================================================================

@router.get(
    "/subscriptions",
    response_model=PaginatedResponse[SubscriptionResponse],
    summary="List subscriptions",
    description="List data source subscriptions",
    responses={
        200: {"description": "List of subscriptions"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def list_subscriptions(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    connector_id: Optional[uuid.UUID] = None,
    status: Optional[SubscriptionStatus] = None,
):
    """List subscriptions"""
    query = select(Subscription).where(
        Subscription.tenant_id == request.state.tenant_id,
        Subscription.is_deleted == False,
    )
    
    if connector_id:
        query = query.where(Subscription.connector_id == connector_id)
    if status:
        query = query.where(Subscription.status == status)
    
    query = query.order_by(Subscription.created_at.desc())
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    subscriptions = result.scalars().all()
    
    return PaginatedResponse(
        items=[SubscriptionResponse.model_validate(s) for s in subscriptions],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.post(
    "/subscriptions",
    response_model=SubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create subscription",
    description="Create a new data source subscription",
    responses={
        201: {"description": "Subscription created"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Connector not found"},
    },
    dependencies=[Depends(require_permission("ingestion:create"))],
)
async def create_subscription(
    request: Request,
    subscription_data: SubscriptionCreate,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Create a new subscription"""
    # Verify connector exists and is accessible
    result = await db_session.execute(
        select(Connector).where(
            Connector.id == subscription_data.connector_id,
            Connector.tenant_id == request.state.tenant_id,
            Connector.is_deleted == False,
        )
    )
    connector = result.scalar_one_or_none()
    
    if not connector:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connector not found",
        )
    
    if not connector.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connector is not active",
        )
    
    subscription = Subscription(
        tenant_id=request.state.tenant_id,
        connector_id=subscription_data.connector_id,
        name=subscription_data.name,
        description=subscription_data.description,
        config=subscription_data.config,
        selection_policy=subscription_data.selection_policy,
        filters=subscription_data.filters,
        schedule_cron=subscription_data.schedule_cron,
        schedule_timezone=subscription_data.schedule_timezone,
        status=SubscriptionStatus.ACTIVE,
    )
    db_session.add(subscription)
    await db_session.commit()
    await db_session.refresh(subscription)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="create",
        resource_type="subscription",
        resource_id=subscription.id,
        new_values={"name": subscription.name, "connector_id": str(subscription.connector_id)},
    )
    
    return SubscriptionResponse.model_validate(subscription)


@router.get(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionResponse,
    summary="Get subscription",
    description="Get subscription details by ID",
    responses={
        200: {"description": "Subscription details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Subscription not found"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def get_subscription(
    request: Request,
    subscription_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get subscription by ID"""
    result = await db_session.execute(
        select(Subscription)
        .options(selectinload(Subscription.connector))
        .where(
            Subscription.id == subscription_id,
            Subscription.tenant_id == request.state.tenant_id,
            Subscription.is_deleted == False,
        )
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )
    
    return SubscriptionResponse.model_validate(subscription)


@router.patch(
    "/subscriptions/{subscription_id}",
    response_model=SubscriptionResponse,
    summary="Update subscription",
    description="Update subscription configuration",
    responses={
        200: {"description": "Subscription updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Subscription not found"},
    },
    dependencies=[Depends(require_permission("ingestion:update"))],
)
async def update_subscription(
    request: Request,
    subscription_id: uuid.UUID,
    subscription_update: SubscriptionUpdate,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Update subscription"""
    result = await db_session.execute(
        select(Subscription).where(
            Subscription.id == subscription_id,
            Subscription.tenant_id == request.state.tenant_id,
            Subscription.is_deleted == False,
        )
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )
    
    update_data = subscription_update.model_dump(exclude_unset=True)
    old_values = {k: getattr(subscription, k) for k in update_data.keys()}
    
    for field, value in update_data.items():
        if field == "status" and isinstance(value, str):
            value = SubscriptionStatus(value)
        setattr(subscription, field, value)
    
    await db_session.commit()
    await db_session.refresh(subscription)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="subscription",
        resource_id=subscription.id,
        old_values=old_values,
        new_values=update_data,
    )
    
    return SubscriptionResponse.model_validate(subscription)


@router.delete(
    "/subscriptions/{subscription_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete subscription",
    description="Soft delete a subscription",
    responses={
        204: {"description": "Subscription deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Subscription not found"},
    },
    dependencies=[Depends(require_permission("ingestion:delete"))],
)
async def delete_subscription(
    request: Request,
    subscription_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete subscription"""
    result = await db_session.execute(
        select(Subscription).where(
            Subscription.id == subscription_id,
            Subscription.tenant_id == request.state.tenant_id,
            Subscription.is_deleted == False,
        )
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )
    
    old_values = {"name": subscription.name, "connector_id": str(subscription.connector_id)}
    
    subscription.is_deleted = True
    subscription.deleted_at = datetime.now(timezone.utc)
    subscription.status = SubscriptionStatus.CANCELLED
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="subscription",
        resource_id=subscription.id,
        old_values=old_values,
    )


# =============================================================================
# Ingestion Job Routes
# =============================================================================

@router.get(
    "/jobs",
    response_model=PaginatedResponse[IngestionJobResponse],
    summary="List ingestion jobs",
    description="List ingestion job executions",
    responses={
        200: {"description": "List of ingestion jobs"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def list_ingestion_jobs(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    subscription_id: Optional[uuid.UUID] = None,
    connector_id: Optional[uuid.UUID] = None,
    status: Optional[IngestionStatus] = None,
):
    """List ingestion jobs"""
    query = select(IngestionJob).where(
        IngestionJob.tenant_id == request.state.tenant_id,
    )
    
    if subscription_id:
        query = query.where(IngestionJob.subscription_id == subscription_id)
    if connector_id:
        query = query.where(IngestionJob.connector_id == connector_id)
    if status:
        query = query.where(IngestionJob.status == status)
    
    query = query.order_by(IngestionJob.created_at.desc())
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    jobs = result.scalars().all()
    
    return PaginatedResponse(
        items=[IngestionJobResponse.model_validate(j) for j in jobs],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.get(
    "/jobs/{job_id}",
    response_model=IngestionJobResponse,
    summary="Get ingestion job",
    description="Get ingestion job details by ID",
    responses={
        200: {"description": "Job details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Job not found"},
    },
    dependencies=[Depends(require_permission("ingestion:read"))],
)
async def get_ingestion_job(
    request: Request,
    job_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get ingestion job by ID"""
    result = await db_session.execute(
        select(IngestionJob)
        .options(
            selectinload(IngestionJob.subscription),
            selectinload(IngestionJob.connector),
        )
        .where(
            IngestionJob.id == job_id,
            IngestionJob.tenant_id == request.state.tenant_id,
        )
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found",
        )
    
    return IngestionJobResponse.model_validate(job)


@router.post(
    "/subscriptions/{subscription_id}/trigger",
    response_model=IngestionJobResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Trigger manual ingestion",
    description="Manually trigger an ingestion job for a subscription",
    responses={
        201: {"description": "Ingestion job created and started"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Subscription not found"},
        409: {"model": ErrorResponse, "description": "Job already running"},
    },
    dependencies=[Depends(require_permission("ingestion:trigger"))],
)
async def trigger_ingestion(
    request: Request,
    subscription_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Manually trigger ingestion for a subscription"""
    result = await db_session.execute(
        select(Subscription)
        .options(selectinload(Subscription.connector))
        .where(
            Subscription.id == subscription_id,
            Subscription.tenant_id == request.state.tenant_id,
            Subscription.is_deleted == False,
        )
    )
    subscription = result.scalar_one_or_none()
    
    if not subscription:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )
    
    if subscription.status != SubscriptionStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subscription is not active (status: {subscription.status.value})",
        )
    
    # Check for running job
    running_job = await db_session.execute(
        select(IngestionJob).where(
            IngestionJob.subscription_id == subscription_id,
            IngestionJob.status.in_([IngestionStatus.PENDING, IngestionStatus.RUNNING]),
        )
    )
    if running_job.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ingestion job already running for this subscription",
        )
    
    # Create job
    job = IngestionJob(
        tenant_id=request.state.tenant_id,
        subscription_id=subscription_id,
        connector_id=subscription.connector_id,
        triggered_by="manual",
        trigger_ref=f"api:{request.state.correlation_id}",
        status=IngestionStatus.PENDING,
        config_snapshot={
            "subscription_config": subscription.config,
            "selection_policy": subscription.selection_policy,
            "filters": subscription.filters,
            "connector_config": subscription.connector.auth_config,
        },
    )
    db_session.add(job)
    await db_session.commit()
    await db_session.refresh(job)
    
    # Update subscription last run
    subscription.last_run_at = datetime.now(timezone.utc)
    subscription.total_runs += 1
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="create",
        resource_type="ingestion_job",
        resource_id=job.id,
        new_values={
            "subscription_id": str(subscription_id),
            "triggered_by": "manual",
        },
    )
    
    # TODO: Trigger actual ingestion via background worker
    # This would typically be done via a message queue
    
    return IngestionJobResponse.model_validate(job)


@router.post(
    "/jobs/{job_id}/cancel",
    response_model=IngestionJobResponse,
    summary="Cancel ingestion job",
    description="Cancel a pending or running ingestion job",
    responses={
        200: {"description": "Job cancelled"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Job not found"},
        409: {"model": ErrorResponse, "description": "Job cannot be cancelled"},
    },
    dependencies=[Depends(require_permission("ingestion:update"))],
)
async def cancel_ingestion_job(
    request: Request,
    job_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Cancel an ingestion job"""
    result = await db_session.execute(
        select(IngestionJob).where(
            IngestionJob.id == job_id,
            IngestionJob.tenant_id == request.state.tenant_id,
        )
    )
    job = result.scalar_one_or_none()
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ingestion job not found",
        )
    
    if job.status not in [IngestionStatus.PENDING, IngestionStatus.RUNNING]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel job with status: {job.status.value}",
        )
    
    old_status = job.status
    job.status = IngestionStatus.CANCELLED
    job.completed_at = datetime.now(timezone.utc)
    job.error_message = "Cancelled by user"
    await db_session.commit()
    await db_session.refresh(job)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="ingestion_job",
        resource_id=job.id,
        old_values={"status": old_status.value},
        new_values={"status": "cancelled"},
    )
    
    return IngestionJobResponse.model_validate(job)


# =============================================================================
# Helpers
# =============================================================================

async def _audit_log(
    session: AsyncSession,
    request: Request,
    action: str,
    resource_type: str,
    resource_id: Optional[uuid.UUID],
    old_values: dict = None,
    new_values: dict = None,
):
    """Create audit log entry"""
    from whatsapp_sync.domain.models import AuditLog
    
    try:
        user = request.state.user if hasattr(request.state, "user") else None
        audit = AuditLog(
            tenant_id=request.state.tenant_id,
            user_id=user.id if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            old_values=old_values or {},
            new_values=new_values or {},
            changed_fields=list((new_values or {}).keys()) if new_values else [],
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
            endpoint=str(request.url.path),
            method=request.method,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        session.add(audit)
        await session.commit()
    except Exception:
        pass

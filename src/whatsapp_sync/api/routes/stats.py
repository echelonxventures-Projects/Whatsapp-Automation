"""
Statistics routes - Dashboard statistics, tenant metrics
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func, and_, text
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    ErrorResponse,
    StatsResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Chat, Contact, IngestionJob, Media, Message, Subscription
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Dashboard Stats
# =============================================================================

@router.get(
    "/dashboard",
    response_model=StatsResponse,
    summary="Get dashboard statistics",
    description="Get comprehensive dashboard statistics for the tenant",
    responses={
        200: {"description": "Dashboard statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_dashboard_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get dashboard statistics"""
    tenant_id = request.state.tenant_id
    
    # Run all count queries in parallel-ish
    contacts_count = await db_session.scalar(
        select(func.count(Contact.id)).where(
            Contact.tenant_id == tenant_id,
            Contact.is_deleted == False,
        )
    )
    
    chats_count = await db_session.scalar(
        select(func.count(Chat.id)).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
        )
    )
    
    messages_count = await db_session.scalar(
        select(func.count(Message.id)).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
        )
    )
    
    media_count = await db_session.scalar(
        select(func.count(Media.id)).where(
            Media.tenant_id == tenant_id,
            Media.is_deleted == False,
        )
    )
    
    # Storage bytes
    storage_bytes = await db_session.scalar(
        select(func.coalesce(func.sum(Media.file_size), 0)).where(
            Media.tenant_id == tenant_id,
            Media.is_deleted == False,
        )
    )
    
    # Last sync time (from ingestion jobs)
    last_sync = await db_session.scalar(
        select(func.max(IngestionJob.completed_at)).where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.status == "completed",
        )
    )
    
    return StatsResponse(
        tenant_id=tenant_id,
        contacts=contacts_count or 0,
        chats=chats_count or 0,
        messages=messages_count or 0,
        media=media_count or 0,
        storage_bytes=storage_bytes or 0,
        last_sync=last_sync,
    )


@router.get(
    "/messages",
    summary="Get message statistics",
    description="Get detailed message statistics and trends",
    responses={
        200: {"description": "Message statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_message_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    days: int = Query(30, ge=1, le=365),
):
    """Get message statistics over time"""
    tenant_id = request.state.tenant_id
    since = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Messages by type
    type_stats = await db_session.execute(
        select(
            Message.message_type,
            func.count(Message.id).label("count")
        ).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
            Message.timestamp >= since,
        ).group_by(Message.message_type)
    )
    
    # Messages by direction
    direction_stats = await db_session.execute(
        select(
            Message.direction,
            func.count(Message.id).label("count")
        ).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
            Message.timestamp >= since,
        ).group_by(Message.direction)
    )
    
    # Messages per day
    daily_stats = await db_session.execute(
        select(
            func.date(Message.timestamp).label("date"),
            func.count(Message.id).label("count")
        ).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
            Message.timestamp >= since,
        ).group_by(func.date(Message.timestamp)).order_by(func.date(Message.timestamp))
    )
    
    # Top chats by message count
    top_chats = await db_session.execute(
        select(
            Message.chat_id,
            func.count(Message.id).label("count")
        ).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
            Message.timestamp >= since,
        ).group_by(Message.chat_id).order_by(func.count(Message.id).desc()).limit(10)
    )
    
    # Top senders
    top_senders = await db_session.execute(
        select(
            Message.sender_id,
            func.count(Message.id).label("count")
        ).where(
            Message.tenant_id == tenant_id,
            Message.is_deleted == False,
            Message.timestamp >= since,
            Message.sender_id.is_not(None),
        ).group_by(Message.sender_id).order_by(func.count(Message.id).desc()).limit(10)
    )
    
    return {
        "period_days": days,
        "by_type": [
            {"type": row.message_type.value, "count": row.count}
            for row in type_stats
        ],
        "by_direction": [
            {"direction": row.direction.value, "count": row.count}
            for row in direction_stats
        ],
        "daily": [
            {"date": row.date.isoformat(), "count": row.count}
            for row in daily_stats
        ],
        "top_chats": [
            {"chat_id": str(row.chat_id), "count": row.count}
            for row in top_chats
        ],
        "top_senders": [
            {"sender_id": str(row.sender_id), "count": row.count}
            for row in top_senders
        ],
    }


@router.get(
    "/chats",
    summary="Get chat statistics",
    description="Get detailed chat statistics",
    responses={
        200: {"description": "Chat statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_chat_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get chat statistics"""
    tenant_id = request.state.tenant_id
    
    # Chats by type
    type_stats = await db_session.execute(
        select(
            Chat.chat_type,
            func.count(Chat.id).label("count")
        ).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
        ).group_by(Chat.chat_type)
    )
    
    # Archived vs active
    archive_stats = await db_session.execute(
        select(
            Chat.is_archived,
            func.count(Chat.id).label("count")
        ).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
        ).group_by(Chat.is_archived)
    )
    
    # Pinned count
    pinned_count = await db_session.scalar(
        select(func.count(Chat.id)).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
            Chat.is_pinned == True,
        )
    )
    
    # Total messages across all chats
    total_messages = await db_session.scalar(
        select(func.coalesce(func.sum(Chat.message_count), 0)).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
        )
    )
    
    # Total unread
    total_unread = await db_session.scalar(
        select(func.coalesce(func.sum(Chat.unread_count), 0)).where(
            Chat.tenant_id == tenant_id,
            Chat.is_deleted == False,
        )
    )
    
    return {
        "by_type": [
            {"type": row.chat_type.value, "count": row.count}
            for row in type_stats
        ],
        "archived": [
            {"is_archived": row.is_archived, "count": row.count}
            for row in archive_stats
        ],
        "pinned": pinned_count or 0,
        "total_messages": total_messages or 0,
        "total_unread": total_unread or 0,
    }


@router.get(
    "/contacts",
    summary="Get contact statistics",
    description="Get detailed contact statistics",
    responses={
        200: {"description": "Contact statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_contact_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get contact statistics"""
    tenant_id = request.state.tenant_id
    
    # Contacts by type
    type_stats = await db_session.execute(
        select(
            Contact.contact_type,
            func.count(Contact.id).label("count")
        ).where(
            Contact.tenant_id == tenant_id,
            Contact.is_deleted == False,
        ).group_by(Contact.contact_type)
    )
    
    # Blocked count
    blocked_count = await db_session.scalar(
        select(func.count(Contact.id)).where(
            Contact.tenant_id == tenant_id,
            Contact.is_deleted == False,
            Contact.is_blocked == True,
        )
    )
    
    # Business count
    business_count = await db_session.scalar(
        select(func.count(Contact.id)).where(
            Contact.tenant_id == tenant_id,
            Contact.is_deleted == False,
            Contact.is_business == True,
        )
    )
    
    # Spam count
    spam_count = await db_session.scalar(
        select(func.count(Contact.id)).where(
            Contact.tenant_id == tenant_id,
            Contact.is_deleted == False,
            Contact.is_spam == True,
        )
    )
    
    return {
        "by_type": [
            {"type": row.contact_type.value, "count": row.count}
            for row in type_stats
        ],
        "blocked": blocked_count or 0,
        "business": business_count or 0,
        "spam": spam_count or 0,
    }


@router.get(
    "/media",
    summary="Get media statistics",
    description="Get detailed media statistics",
    responses={
        200: {"description": "Media statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_media_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get media statistics"""
    tenant_id = request.state.tenant_id
    
    # Media by type
    type_stats = await db_session.execute(
        select(
            Media.media_type,
            func.count(Media.id).label("count"),
            func.coalesce(func.sum(Media.file_size), 0).label("total_size")
        ).where(
            Media.tenant_id == tenant_id,
            Media.is_deleted == False,
        ).group_by(Media.media_type)
    )
    
    # Total storage
    total_size = await db_session.scalar(
        select(func.coalesce(func.sum(Media.file_size), 0)).where(
            Media.tenant_id == tenant_id,
            Media.is_deleted == False,
        )
    )
    
    # Total count
    total_count = await db_session.scalar(
        select(func.count(Media.id)).where(
            Media.tenant_id == tenant_id,
            Media.is_deleted == False,
        )
    )
    
    return {
        "total_count": total_count or 0,
        "total_size_bytes": total_size or 0,
        "by_type": [
            {
                "type": row.media_type.value,
                "count": row.count,
                "total_size_bytes": row.total_size
            }
            for row in type_stats
        ],
    }


@router.get(
    "/ingestion",
    summary="Get ingestion statistics",
    description="Get ingestion pipeline statistics",
    responses={
        200: {"description": "Ingestion statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("stats:read"))],
)
async def get_ingestion_stats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    days: int = Query(30, ge=1, le=365),
):
    """Get ingestion pipeline statistics"""
    tenant_id = request.state.tenant_id
    since = datetime.now(timezone.utc) - timedelta(days=days)
    
    # Jobs by status
    status_stats = await db_session.execute(
        select(
            IngestionJob.status,
            func.count(IngestionJob.id).label("count")
        ).where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.created_at >= since,
        ).group_by(IngestionJob.status)
    )
    
    # Jobs by trigger
    trigger_stats = await db_session.execute(
        select(
            IngestionJob.triggered_by,
            func.count(IngestionJob.id).label("count")
        ).where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.created_at >= since,
        ).group_by(IngestionJob.triggered_by)
    )
    
    # Total items processed
    totals = await db_session.execute(
        select(
            func.coalesce(func.sum(IngestionJob.total_items), 0),
            func.coalesce(func.sum(IngestionJob.processed_items), 0),
            func.coalesce(func.sum(IngestionJob.successful_items), 0),
            func.coalesce(func.sum(IngestionJob.failed_items), 0),
            func.coalesce(func.sum(IngestionJob.new_messages), 0),
            func.coalesce(func.sum(IngestionJob.new_contacts), 0),
            func.coalesce(func.sum(IngestionJob.new_chats), 0),
            func.coalesce(func.sum(IngestionJob.new_media), 0),
        ).where(
            IngestionJob.tenant_id == tenant_id,
            IngestionJob.created_at >= since,
        )
    )
    total_row = totals.first()
    
    # Subscription stats
    sub_stats = await db_session.execute(
        select(
            Subscription.status,
            func.count(Subscription.id).label("count")
        ).where(
            Subscription.tenant_id == tenant_id,
            Subscription.is_deleted == False,
        ).group_by(Subscription.status)
    )
    
    return {
        "period_days": days,
        "jobs_by_status": [
            {"status": row.status.value, "count": row.count}
            for row in status_stats
        ],
        "jobs_by_trigger": [
            {"trigger": row.triggered_by, "count": row.count}
            for row in trigger_stats
        ],
        "totals": {
            "total_items": total_row[0] or 0,
            "processed_items": total_row[1] or 0,
            "successful_items": total_row[2] or 0,
            "failed_items": total_row[3] or 0,
            "new_messages": total_row[4] or 0,
            "new_contacts": total_row[5] or 0,
            "new_chats": total_row[6] or 0,
            "new_media": total_row[7] or 0,
        },
        "subscriptions_by_status": [
            {"status": row.status.value, "count": row.count}
            for row in sub_stats
        ],
    }

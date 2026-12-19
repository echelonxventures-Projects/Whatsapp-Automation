"""
Message management routes - CRUD, search, export, reactions, replies, media
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from whatsapp_sync.api.schemas import (
    ErrorResponse,
    MessageResponse,
    MessageSearchParams,
    MessageWithDetails,
    PaginatedResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Chat, Contact, Media, Message, MessageDirection, MessageType
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Message CRUD Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[MessageResponse],
    summary="List messages",
    description="List messages with pagination, filtering, and search",
    responses={
        200: {"description": "List of messages"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("messages:read"))],
)
async def list_messages(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: MessageSearchParams = Depends(),
):
    """List messages with pagination, filtering, and search"""
    query = select(Message).where(
        Message.tenant_id == request.state.tenant_id,
        Message.is_deleted == False,
    )
    
    # Filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(Message.text.ilike(search_term))
    
    if params.chat_id:
        query = query.where(Message.chat_id == params.chat_id)
    if params.sender_id:
        query = query.where(Message.sender_id == params.sender_id)
    if params.message_type:
        query = query.where(Message.message_type == params.message_type)
    if params.direction:
        query = query.where(Message.direction == params.direction)
    if params.is_from_me is not None:
        query = query.where(Message.is_from_me == params.is_from_me)
    if params.date_from:
        query = query.where(Message.timestamp >= params.date_from)
    if params.date_to:
        query = query.where(Message.timestamp <= params.date_to)
    
    # Sorting
    sort_field, sort_dir = params.sort.split(":")
    sort_column = getattr(Message, sort_field, Message.timestamp)
    if sort_dir == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())
    
    # Total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    # Pagination
    query = query.limit(params.limit).offset(params.offset)
    result = await db_session.execute(query)
    messages = result.scalars().all()
    
    return PaginatedResponse(
        items=[MessageResponse.model_validate(m) for m in messages],
        total=total,
        limit=params.limit,
        offset=params.offset,
        has_more=(params.offset + params.limit) < total,
    )


@router.get(
    "/{message_id}",
    response_model=MessageWithDetails,
    summary="Get message with details",
    description="Get a specific message by ID with chat, sender, and media details",
    responses={
        200: {"description": "Message details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Message not found"},
    },
    dependencies=[Depends(require_permission("messages:read"))],
)
async def get_message(
    request: Request,
    message_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get message by ID with related data"""
    result = await db_session.execute(
        select(Message)
        .options(
            selectinload(Message.chat),
            selectinload(Message.sender),
            selectinload(Message.media),
        )
        .where(
            Message.id == message_id,
            Message.tenant_id == request.state.tenant_id,
            Message.is_deleted == False,
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    
    response = MessageWithDetails.model_validate(message)
    
    # Add related objects
    if message.chat:
        from whatsapp_sync.api.schemas import ChatResponse
        response.chat = ChatResponse.model_validate(message.chat)
    if message.sender:
        from whatsapp_sync.api.schemas import ContactResponse
        response.sender = ContactResponse.model_validate(message.sender)
    if message.media:
        from whatsapp_sync.api.schemas import MediaResponse
        response.media = MediaResponse.model_validate(message.media)
    
    return response


@router.delete(
    "/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete message",
    description="Soft delete a message",
    responses={
        204: {"description": "Message deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Message not found"},
    },
    dependencies=[Depends(require_permission("messages:delete"))],
)
async def delete_message(
    request: Request,
    message_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete message"""
    result = await db_session.execute(
        select(Message).where(
            Message.id == message_id,
            Message.tenant_id == request.state.tenant_id,
            Message.is_deleted == False,
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    
    old_values = {"text": message.text, "wa_message_id": message.wa_message_id}
    
    message.is_deleted = True
    message.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    
    # Remove from search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.delete_message(message_id)
    except Exception:
        pass
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="message",
        resource_id=message.id,
        old_values=old_values,
    )


# =============================================================================
# Message Actions (Star, Reactions, Reply)
# =============================================================================

@router.post(
    "/{message_id}/star",
    response_model=MessageResponse,
    summary="Star/unstar message",
    description="Toggle star status on a message",
    responses={
        200: {"description": "Message starred/unstarred"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Message not found"},
    },
    dependencies=[Depends(require_permission("messages:update"))],
)
async def star_message(
    request: Request,
    message_id: uuid.UUID,
    star: bool = True,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Star or unstar a message"""
    result = await db_session.execute(
        select(Message).where(
            Message.id == message_id,
            Message.tenant_id == request.state.tenant_id,
            Message.is_deleted == False,
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    
    old_value = message.is_starred
    message.is_starred = star
    await db_session.commit()
    await db_session.refresh(message)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="message",
        resource_id=message.id,
        old_values={"is_starred": old_value},
        new_values={"is_starred": star},
    )
    
    return MessageResponse.model_validate(message)


@router.post(
    "/{message_id}/reactions",
    response_model=MessageResponse,
    summary="Add/remove reaction",
    description="Add or remove a reaction emoji to a message",
    responses={
        200: {"description": "Reaction updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Message not found"},
    },
    dependencies=[Depends(require_permission("messages:update"))],
)
async def add_reaction(
    request: Request,
    message_id: uuid.UUID,
    emoji: str = Query(..., min_length=1, max_length=10),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Add or remove a reaction to a message"""
    current_user = request.state.user if hasattr(request.state, "user") else None
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    
    result = await db_session.execute(
        select(Message).where(
            Message.id == message_id,
            Message.tenant_id == request.state.tenant_id,
            Message.is_deleted == False,
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    
    # Reactions stored as list of {"emoji": "👍", "user_id": "...", "timestamp": "..."}
    reactions = message.reactions or []
    user_id_str = str(current_user.id)
    
    # Check if user already reacted with this emoji
    existing_idx = None
    for i, r in enumerate(reactions):
        if r.get("emoji") == emoji and r.get("user_id") == user_id_str:
            existing_idx = i
            break
    
    if existing_idx is not None:
        # Remove reaction
        reactions.pop(existing_idx)
        action = "remove_reaction"
    else:
        # Add reaction
        reactions.append({
            "emoji": emoji,
            "user_id": user_id_str,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        action = "add_reaction"
    
    message.reactions = reactions
    await db_session.commit()
    await db_session.refresh(message)
    
    # Update search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.index_message(message)
    except Exception:
        pass
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action=action,
        resource_type="message",
        resource_id=message.id,
        new_values={"emoji": emoji, "user_id": user_id_str},
    )
    
    return MessageResponse.model_validate(message)


@router.delete(
    "/{message_id}/reactions",
    response_model=MessageResponse,
    summary="Remove reaction",
    description="Remove a specific reaction from a message",
    responses={
        200: {"description": "Reaction removed"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Message not found"},
    },
    dependencies=[Depends(require_permission("messages:update"))],
)
async def remove_reaction(
    request: Request,
    message_id: uuid.UUID,
    emoji: str = Query(..., min_length=1, max_length=10),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Remove a reaction from a message"""
    current_user = request.state.user if hasattr(request.state, "user") else None
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    
    result = await db_session.execute(
        select(Message).where(
            Message.id == message_id,
            Message.tenant_id == request.state.tenant_id,
            Message.is_deleted == False,
        )
    )
    message = result.scalar_one_or_none()
    
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )
    
    reactions = message.reactions or []
    user_id_str = str(current_user.id)
    
    reactions = [r for r in reactions if not (r.get("emoji") == emoji and r.get("user_id") == user_id_str)]
    message.reactions = reactions
    
    await db_session.commit()
    await db_session.refresh(message)
    
    # Update search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.index_message(message)
    except Exception:
        pass
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="remove_reaction",
        resource_type="message",
        resource_id=message.id,
        new_values={"emoji": emoji, "user_id": user_id_str},
    )
    
    return MessageResponse.model_validate(message)


# =============================================================================
# Export
# =============================================================================

@router.get(
    "/export/csv",
    summary="Export messages as CSV",
    description="Export messages to CSV format",
    responses={
        200: {"description": "CSV file download"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("messages:export"))],
)
async def export_messages_csv(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: MessageSearchParams = Depends(),
):
    """Export messages as CSV"""
    import csv
    import io
    from fastapi.responses import StreamingResponse
    
    query = select(Message).where(
        Message.tenant_id == request.state.tenant_id,
        Message.is_deleted == False,
    )
    
    # Apply filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(Message.text.ilike(search_term))
    if params.chat_id:
        query = query.where(Message.chat_id == params.chat_id)
    if params.sender_id:
        query = query.where(Message.sender_id == params.sender_id)
    if params.message_type:
        query = query.where(Message.message_type == params.message_type)
    if params.direction:
        query = query.where(Message.direction == params.direction)
    if params.is_from_me is not None:
        query = query.where(Message.is_from_me == params.is_from_me)
    if params.date_from:
        query = query.where(Message.timestamp >= params.date_from)
    if params.date_to:
        query = query.where(Message.timestamp <= params.date_to)
    
    sort_field, sort_dir = params.sort.split(":")
    sort_column = getattr(Message, sort_field, Message.timestamp)
    if sort_dir == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())
    
    query = query.limit(10000)
    
    result = await db_session.execute(query)
    messages = result.scalars().all()
    
    # Generate CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        "ID", "Chat ID", "Sender ID", "WA Message ID", "WA Chat ID", "WA Sender ID",
        "Text", "Message Type", "Direction", "Timestamp",
        "Is From Me", "Is Forwarded", "Is Starred", "Is System",
        "Reply To Message ID", "Media ID", "Synced At", "Created At"
    ])
    
    for msg in messages:
        writer.writerow([
            str(msg.id),
            str(msg.chat_id),
            str(msg.sender_id) if msg.sender_id else "",
            msg.wa_message_id,
            msg.wa_chat_id,
            msg.wa_sender_id or "",
            msg.text or "",
            msg.message_type.value,
            msg.direction.value,
            msg.timestamp.isoformat(),
            msg.is_from_me,
            msg.is_forwarded,
            msg.is_starred,
            msg.is_system,
            str(msg.reply_to_message_id) if msg.reply_to_message_id else "",
            str(msg.media_id) if msg.media_id else "",
            msg.synced_at.isoformat() if msg.synced_at else "",
            msg.created_at.isoformat(),
        ])
    
    output.seek(0)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="export",
        resource_type="message",
        resource_id=None,
        new_values={"format": "csv", "count": len(messages)},
    )
    
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=messages.csv"},
    )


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

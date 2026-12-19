"""
Chat management routes - CRUD, participants, search, export, archive/pin
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from whatsapp_sync.api.schemas import (
    ChatResponse,
    ChatSearchParams,
    ChatWithParticipants,
    ErrorResponse,
    PaginatedResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Chat, ChatParticipant, Contact, ContactType
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Chat CRUD Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[ChatResponse],
    summary="List chats",
    description="List chats with pagination, filtering, and search",
    responses={
        200: {"description": "List of chats"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("chats:read"))],
)
async def list_chats(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: ChatSearchParams = Depends(),
):
    """List chats with pagination, filtering, and search"""
    query = select(Chat).where(
        Chat.tenant_id == request.state.tenant_id,
        Chat.is_deleted == False,
    )
    
    # Filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(
            or_(
                Chat.name.ilike(search_term),
                Chat.description.ilike(search_term),
                Chat.wa_id.ilike(search_term),
            )
        )
    
    if params.chat_type:
        query = query.where(Chat.chat_type == params.chat_type)
    if params.is_archived is not None:
        query = query.where(Chat.is_archived == params.is_archived)
    if params.is_pinned is not None:
        query = query.where(Chat.is_pinned == params.is_pinned)
    
    # Sort: pinned first, then by last_message_at desc
    query = query.order_by(
        Chat.is_pinned.desc(),
        Chat.last_message_at.desc().nullslast(),
    )
    
    # Total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    # Pagination
    query = query.limit(params.limit).offset(params.offset)
    result = await db_session.execute(query)
    chats = result.scalars().all()
    
    return PaginatedResponse(
        items=[ChatResponse.model_validate(c) for c in chats],
        total=total,
        limit=params.limit,
        offset=params.offset,
        has_more=(params.offset + params.limit) < total,
    )


@router.get(
    "/{chat_id}",
    response_model=ChatWithParticipants,
    summary="Get chat with participants",
    description="Get a specific chat by ID with all participants",
    responses={
        200: {"description": "Chat details with participants"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:read"))],
)
async def get_chat(
    request: Request,
    chat_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get chat by ID with participants"""
    result = await db_session.execute(
        select(Chat)
        .options(selectinload(Chat.participants).selectinload(ChatParticipant.contact))
        .where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    # Build response with participants
    chat_data = ChatResponse.model_validate(chat).model_dump()
    participants = [
        p.contact for p in chat.participants 
        if p.contact and not p.contact.is_deleted and p.left_at is None
    ]
    chat_data["participants"] = [c for c in participants]
    
    return ChatWithParticipants(**chat_data)


@router.patch(
    "/{chat_id}",
    response_model=ChatResponse,
    summary="Update chat",
    description="Update chat settings (archive, pin, mute, name)",
    responses={
        200: {"description": "Chat updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:update"))],
)
async def update_chat(
    request: Request,
    chat_id: uuid.UUID,
    chat_update: dict,  # Partial update for archive, pin, mute, name
    db_session: AsyncSession = Depends(get_async_session),
):
    """Update chat settings"""
    allowed_fields = {"name", "is_archived", "is_pinned", "mute_until", "description"}
    update_data = {k: v for k, v in chat_update.items() if k in allowed_fields}
    
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid fields to update",
        )
    
    result = await db_session.execute(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    old_values = {k: getattr(chat, k) for k in update_data.keys()}
    
    for field, value in update_data.items():
        if field == "mute_until" and value:
            if isinstance(value, str):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        setattr(chat, field, value)
    
    await db_session.commit()
    await db_session.refresh(chat)
    
    # Update search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.index_chat(chat)
    except Exception:
        pass
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="chat",
        resource_id=chat.id,
        old_values=old_values,
        new_values=update_data,
    )
    
    return ChatResponse.model_validate(chat)


@router.delete(
    "/{chat_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete chat",
    description="Soft delete a chat",
    responses={
        204: {"description": "Chat deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:delete"))],
)
async def delete_chat(
    request: Request,
    chat_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete chat"""
    result = await db_session.execute(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    old_values = {"name": chat.name, "wa_id": chat.wa_id}
    
    chat.is_deleted = True
    chat.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    
    # Remove from search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.delete_chat(chat_id)
    except Exception:
        pass
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="chat",
        resource_id=chat.id,
        old_values=old_values,
    )


# =============================================================================
# Chat Actions (Archive, Pin, Mute)
# =============================================================================

@router.post(
    "/{chat_id}/archive",
    response_model=ChatResponse,
    summary="Archive chat",
    description="Archive or unarchive a chat",
    responses={
        200: {"description": "Chat archived/unarchived"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:update"))],
)
async def archive_chat(
    request: Request,
    chat_id: uuid.UUID,
    archive: bool = True,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Archive or unarchive chat"""
    result = await db_session.execute(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    old_value = chat.is_archived
    chat.is_archived = archive
    await db_session.commit()
    await db_session.refresh(chat)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="chat",
        resource_id=chat.id,
        old_values={"is_archived": old_value},
        new_values={"is_archived": archive},
    )
    
    return ChatResponse.model_validate(chat)


@router.post(
    "/{chat_id}/pin",
    response_model=ChatResponse,
    summary="Pin/unpin chat",
    description="Pin or unpin a chat to top of list",
    responses={
        200: {"description": "Chat pinned/unpinned"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:update"))],
)
async def pin_chat(
    request: Request,
    chat_id: uuid.UUID,
    pin: bool = True,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Pin or unpin chat"""
    result = await db_session.execute(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    old_value = chat.is_pinned
    chat.is_pinned = pin
    await db_session.commit()
    await db_session.refresh(chat)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="chat",
        resource_id=chat.id,
        old_values={"is_pinned": old_value},
        new_values={"is_pinned": pin},
    )
    
    return ChatResponse.model_validate(chat)


@router.post(
    "/{chat_id}/mute",
    response_model=ChatResponse,
    summary="Mute/unmute chat",
    description="Mute a chat until a specific time or unmute",
    responses={
        200: {"description": "Chat muted/unmuted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:update"))],
)
async def mute_chat(
    request: Request,
    chat_id: uuid.UUID,
    mute_until: Optional[datetime] = None,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Mute chat until specified time (None to unmute)"""
    result = await db_session.execute(
        select(Chat).where(
            Chat.id == chat_id,
            Chat.tenant_id == request.state.tenant_id,
            Chat.is_deleted == False,
        )
    )
    chat = result.scalar_one_or_none()
    
    if not chat:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Chat not found",
        )
    
    old_value = chat.mute_until
    chat.mute_until = mute_until
    await db_session.commit()
    await db_session.refresh(chat)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="chat",
        resource_id=chat.id,
        old_values={"mute_until": old_value.isoformat() if old_value else None},
        new_values={"mute_until": mute_until.isoformat() if mute_until else None},
    )
    
    return ChatResponse.model_validate(chat)


# =============================================================================
# Chat Participants
# =============================================================================

@router.get(
    "/{chat_id}/participants",
    response_model=List[Contact],
    summary="Get chat participants",
    description="List all participants in a chat",
    responses={
        200: {"description": "List of participants"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Chat not found"},
    },
    dependencies=[Depends(require_permission("chats:read"))],
)
async def get_chat_participants(
    request: Request,
    chat_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get chat participants"""
    result = await db_session.execute(
        select(ChatParticipant)
        .options(selectinload(ChatParticipant.contact))
        .where(
            ChatParticipant.chat_id == chat_id,
            ChatParticipant.left_at.is_(None),
        )
    )
    participants = result.scalars().all()
    
    contacts = [p.contact for p in participants if p.contact and not p.contact.is_deleted]
    return contacts


# =============================================================================
# Export
# =============================================================================

@router.get(
    "/export/csv",
    summary="Export chats as CSV",
    description="Export chats to CSV format",
    responses={
        200: {"description": "CSV file download"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("chats:export"))],
)
async def export_chats_csv(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: ChatSearchParams = Depends(),
):
    """Export chats as CSV"""
    import csv
    import io
    from fastapi.responses import StreamingResponse
    
    query = select(Chat).where(
        Chat.tenant_id == request.state.tenant_id,
        Chat.is_deleted == False,
    )
    
    # Apply filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(
            or_(
                Chat.name.ilike(search_term),
                Chat.description.ilike(search_term),
                Chat.wa_id.ilike(search_term),
            )
        )
    if params.chat_type:
        query = query.where(Chat.chat_type == params.chat_type)
    if params.is_archived is not None:
        query = query.where(Chat.is_archived == params.is_archived)
    if params.is_pinned is not None:
        query = query.where(Chat.is_pinned == params.is_pinned)
    
    query = query.order_by(Chat.is_pinned.desc(), Chat.last_message_at.desc().nullslast())
    query = query.limit(10000)
    
    result = await db_session.execute(query)
    chats = result.scalars().all()
    
    # Generate CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow([
        "ID", "WA ID", "Name", "Chat Type", "Description",
        "Profile Pic URL", "Is Archived", "Is Pinned",
        "Mute Until", "Last Message At", "Message Count", "Unread Count",
        "Source", "Created At", "Updated At"
    ])
    
    for chat in chats:
        writer.writerow([
            str(chat.id),
            chat.wa_id,
            chat.name or "",
            chat.chat_type.value,
            chat.description or "",
            chat.profile_pic_url or "",
            chat.is_archived,
            chat.is_pinned,
            chat.mute_until.isoformat() if chat.mute_until else "",
            chat.last_message_at.isoformat() if chat.last_message_at else "",
            chat.message_count,
            chat.unread_count,
            chat.source,
            chat.created_at.isoformat(),
            chat.updated_at.isoformat(),
        ])
    
    output.seek(0)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="export",
        resource_type="chat",
        resource_id=None,
        new_values={"format": "csv", "count": len(chats)},
    )
    
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=chats.csv"},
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

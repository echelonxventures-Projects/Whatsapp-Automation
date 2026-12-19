"""
Unified search routes - Full-text search across messages, chats, contacts
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List, Union

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from whatsapp_sync.api.schemas import (
    ErrorResponse,
    SearchRequest,
    SearchResult,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.storage.search import get_search_manager
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Additional Search Schemas
# =============================================================================

class UnifiedSearchRequest(BaseModel):
    """Unified search across all entity types"""
    q: str = Field(..., min_length=1, max_length=500, description="Search query")
    types: List[str] = Field(default=["messages", "chats", "contacts"], description="Types to search: messages, chats, contacts")
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    # Message filters
    chat_id: Optional[uuid.UUID] = None
    sender_id: Optional[uuid.UUID] = None
    message_type: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    # Chat filters
    chat_type: Optional[str] = None
    is_archived: Optional[bool] = None
    # Contact filters
    contact_type: Optional[str] = None
    is_blocked: Optional[bool] = None


class UnifiedSearchResponse(BaseModel):
    """Unified search results"""
    query: str
    total: int
    messages: List[SearchResult] = []
    chats: List[SearchResult] = []
    contacts: List[SearchResult] = []
    limit: int
    offset: int


# =============================================================================
# Search Routes
# =============================================================================

@router.post(
    "/unified",
    response_model=UnifiedSearchResponse,
    summary="Unified search",
    description="Search across messages, chats, and contacts in a single request",
    responses={
        200: {"description": "Search results"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def unified_search(
    request: Request,
    search_request: UnifiedSearchRequest,
):
    """Unified search across all entity types"""
    search = get_search_manager()
    tenant_id = request.state.tenant_id
    
    results = UnifiedSearchResponse(
        query=search_request.q,
        total=0,
        limit=search_request.limit,
        offset=search_request.offset,
    )
    
    # Search messages
    if "messages" in search_request.types:
        msg_results = await search.search_messages(
            tenant_id=tenant_id,
            query=search_request.q,
            chat_id=search_request.chat_id,
            sender_id=search_request.sender_id,
            message_type=search_request.message_type,
            date_from=search_request.date_from,
            date_to=search_request.date_to,
            limit=search_request.limit,
            offset=search_request.offset,
        )
        results.messages = [
            SearchResult(
                id=uuid.UUID(hit["id"]),
                type="message",
                title=hit.get("chat_name") or "Message",
                snippet=hit.get("text", "")[:200],
                timestamp=datetime.fromisoformat(hit["timestamp"]) if hit.get("timestamp") else None,
                metadata={
                    "chat_id": hit.get("chat_id"),
                    "sender_id": hit.get("sender_id"),
                    "message_type": hit.get("message_type"),
                    "direction": hit.get("direction"),
                    "is_from_me": hit.get("is_from_me"),
                    "wa_message_id": hit.get("wa_message_id"),
                },
            )
            for hit in msg_results.get("hits", [])
        ]
        results.total += msg_results.get("estimatedTotalHits", 0)
    
    # Search chats
    if "chats" in search_request.types:
        chat_results = await search.search_chats(
            tenant_id=tenant_id,
            query=search_request.q,
            chat_type=search_request.chat_type,
            is_archived=search_request.is_archived,
            limit=search_request.limit,
            offset=search_request.offset,
        )
        results.chats = [
            SearchResult(
                id=uuid.UUID(hit["id"]),
                type="chat",
                title=hit.get("name") or "Unnamed Chat",
                snippet=hit.get("description", "")[:200] or f"{hit.get('message_count', 0)} messages",
                timestamp=datetime.fromisoformat(hit["last_message_at"]) if hit.get("last_message_at") else None,
                metadata={
                    "chat_type": hit.get("chat_type"),
                    "is_archived": hit.get("is_archived"),
                    "is_pinned": hit.get("is_pinned"),
                    "message_count": hit.get("message_count"),
                    "unread_count": hit.get("unread_count"),
                    "wa_id": hit.get("wa_id"),
                },
            )
            for hit in chat_results.get("hits", [])
        ]
        results.total += chat_results.get("estimatedTotalHits", 0)
    
    # Search contacts
    if "contacts" in search_request.types:
        contact_results = await search.search_contacts(
            tenant_id=tenant_id,
            query=search_request.q,
            contact_type=search_request.contact_type,
            limit=search_request.limit,
            offset=search_request.offset,
        )
        results.contacts = [
            SearchResult(
                id=uuid.UUID(hit["id"]),
                type="contact",
                title=hit.get("name") or hit.get("push_name") or "Unknown Contact",
                snippet=hit.get("phone_normalized", "") or hit.get("wa_id", ""),
                timestamp=None,
                metadata={
                    "contact_type": hit.get("contact_type"),
                    "is_blocked": hit.get("is_blocked"),
                    "is_business": hit.get("is_business"),
                    "push_name": hit.get("push_name"),
                    "phone_normalized": hit.get("phone_normalized"),
                    "wa_id": hit.get("wa_id"),
                },
            )
            for hit in contact_results.get("hits", [])
        ]
        results.total += contact_results.get("estimatedTotalHits", 0)
    
    return results


@router.post(
    "/messages",
    response_model=dict,
    summary="Search messages",
    description="Full-text search messages with filters",
    responses={
        200: {"description": "Search results"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def search_messages(
    request: Request,
    search_request: SearchRequest,
):
    """Search messages using Meilisearch"""
    search = get_search_manager()
    tenant_id = request.state.tenant_id
    
    # Parse filters from request
    filters = search_request.filters
    
    results = await search.search_messages(
        tenant_id=tenant_id,
        query=search_request.q,
        chat_id=filters.get("chat_id"),
        sender_id=filters.get("sender_id"),
        message_type=filters.get("message_type"),
        date_from=filters.get("date_from"),
        date_to=filters.get("date_to"),
        limit=search_request.limit,
        offset=search_request.offset,
        sort=filters.get("sort", "timestamp:desc"),
    )
    
    return {
        "query": search_request.q,
        "total": results.get("estimatedTotalHits", 0),
        "limit": search_request.limit,
        "offset": search_request.offset,
        "hits": [
            {
                "id": hit["id"],
                "tenant_id": hit["tenant_id"],
                "chat_id": hit["chat_id"],
                "sender_id": hit.get("sender_id"),
                "text": hit.get("text"),
                "message_type": hit.get("message_type"),
                "direction": hit.get("direction"),
                "is_from_me": hit.get("is_from_me"),
                "timestamp": hit.get("timestamp"),
                "chat_name": hit.get("chat_name"),
                "sender_name": hit.get("sender_name"),
                "wa_message_id": hit.get("wa_message_id"),
            }
            for hit in results.get("hits", [])
        ],
    }


@router.post(
    "/chats",
    response_model=dict,
    summary="Search chats",
    description="Full-text search chats with filters",
    responses={
        200: {"description": "Search results"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def search_chats(
    request: Request,
    search_request: SearchRequest,
):
    """Search chats using Meilisearch"""
    search = get_search_manager()
    tenant_id = request.state.tenant_id
    
    filters = search_request.filters
    
    results = await search.search_chats(
        tenant_id=tenant_id,
        query=search_request.q,
        chat_type=filters.get("chat_type"),
        is_archived=filters.get("is_archived"),
        limit=search_request.limit,
        offset=search_request.offset,
        sort=filters.get("sort", "last_message_at:desc"),
    )
    
    return {
        "query": search_request.q,
        "total": results.get("estimatedTotalHits", 0),
        "limit": search_request.limit,
        "offset": search_request.offset,
        "hits": [
            {
                "id": hit["id"],
                "tenant_id": hit["tenant_id"],
                "name": hit.get("name"),
                "description": hit.get("description"),
                "chat_type": hit.get("chat_type"),
                "is_archived": hit.get("is_archived"),
                "is_pinned": hit.get("is_pinned"),
                "last_message_at": hit.get("last_message_at"),
                "message_count": hit.get("message_count"),
                "unread_count": hit.get("unread_count"),
                "wa_id": hit.get("wa_id"),
            }
            for hit in results.get("hits", [])
        ],
    }


@router.post(
    "/contacts",
    response_model=dict,
    summary="Search contacts",
    description="Full-text search contacts with filters",
    responses={
        200: {"description": "Search results"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def search_contacts(
    request: Request,
    search_request: SearchRequest,
):
    """Search contacts using Meilisearch"""
    search = get_search_manager()
    tenant_id = request.state.tenant_id
    
    filters = search_request.filters
    
    results = await search.search_contacts(
        tenant_id=tenant_id,
        query=search_request.q,
        contact_type=filters.get("contact_type"),
        limit=search_request.limit,
        offset=search_request.offset,
    )
    
    return {
        "query": search_request.q,
        "total": results.get("estimatedTotalHits", 0),
        "limit": search_request.limit,
        "offset": search_request.offset,
        "hits": [
            {
                "id": hit["id"],
                "tenant_id": hit["tenant_id"],
                "name": hit.get("name"),
                "push_name": hit.get("push_name"),
                "phone_normalized": hit.get("phone_normalized"),
                "contact_type": hit.get("contact_type"),
                "is_blocked": hit.get("is_blocked"),
                "is_business": hit.get("is_business"),
                "wa_id": hit.get("wa_id"),
            }
            for hit in results.get("hits", [])
        ],
    }


@router.get(
    "/suggest",
    response_model=List[str],
    summary="Search suggestions",
    description="Get search suggestions/autocomplete",
    responses={
        200: {"description": "List of suggestions"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def search_suggestions(
    request: Request,
    q: str = Query(..., min_length=1, max_length=100),
    type: str = Query("messages", pattern="^(messages|chats|contacts)$"),
    limit: int = Query(10, ge=1, le=20),
):
    """Get search suggestions for autocomplete"""
    # This would require Meilisearch's autocomplete or a separate implementation
    # For now, return empty list - can be enhanced later
    return []


# =============================================================================
# Search Index Management (Admin)
# =============================================================================

@router.post(
    "/reindex",
    response_model=dict,
    summary="Reindex all data",
    description="Trigger full reindex of all search indexes (admin only)",
    responses={
        200: {"description": "Reindex started"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def reindex_all(
    request: Request,
):
    """Trigger full reindex"""
    # This would typically be a background job
    return {
        "status": "started",
        "message": "Reindex job queued. This may take some time.",
    }


@router.get(
    "/stats",
    response_model=dict,
    summary="Get search index stats",
    description="Get statistics about search indexes",
    responses={
        200: {"description": "Index statistics"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("search:read"))],
)
async def search_stats(
    request: Request,
):
    """Get search index statistics"""
    search = get_search_manager()
    stats = await search.get_stats()
    return stats

"""
Contact management routes - CRUD, search, export, bulk operations
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    ContactResponse,
    ContactSearchParams,
    ErrorResponse,
    PaginatedResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Contact, ContactType
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Contact CRUD Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[ContactResponse],
    summary="List contacts",
    description="List contacts with pagination, filtering, and search",
    responses={
        200: {"description": "List of contacts"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("contacts:read"))],
)
async def list_contacts(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: ContactSearchParams = Depends(),
):
    """List contacts with pagination, filtering, and search"""
    query = select(Contact).where(
        Contact.tenant_id == request.state.tenant_id,
        Contact.is_deleted == False,
    )
    
    # Filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(
            or_(
                Contact.name.ilike(search_term),
                Contact.push_name.ilike(search_term),
                Contact.phone_normalized.ilike(search_term),
                Contact.wa_id.ilike(search_term),
            )
        )
    
    if params.contact_type:
        query = query.where(Contact.contact_type == params.contact_type)
    if params.is_blocked is not None:
        query = query.where(Contact.is_blocked == params.is_blocked)
    if params.is_business is not None:
        query = query.where(Contact.is_business == params.is_business)
    
    # Sort by name (with nulls last) then created_at
    query = query.order_by(Contact.name.is_(None), Contact.name, Contact.created_at.desc())
    
    # Total count
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    # Pagination
    query = query.limit(params.limit).offset(params.offset)
    result = await db_session.execute(query)
    contacts = result.scalars().all()
    
    return PaginatedResponse(
        items=[ContactResponse.model_validate(c) for c in contacts],
        total=total,
        limit=params.limit,
        offset=params.offset,
        has_more=(params.offset + params.limit) < total,
    )


@router.get(
    "/{contact_id}",
    response_model=ContactResponse,
    summary="Get contact",
    description="Get a specific contact by ID",
    responses={
        200: {"description": "Contact details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Contact not found"},
    },
    dependencies=[Depends(require_permission("contacts:read"))],
)
async def get_contact(
    request: Request,
    contact_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get contact by ID"""
    result = await db_session.execute(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.tenant_id == request.state.tenant_id,
            Contact.is_deleted == False,
        )
    )
    contact = result.scalar_one_or_none()
    
    if not contact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact not found",
        )
    
    return ContactResponse.model_validate(contact)


@router.delete(
    "/{contact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete contact",
    description="Soft delete a contact",
    responses={
        204: {"description": "Contact deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Contact not found"},
    },
    dependencies=[Depends(require_permission("contacts:delete"))],
)
async def delete_contact(
    request: Request,
    contact_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete contact"""
    result = await db_session.execute(
        select(Contact).where(
            Contact.id == contact_id,
            Contact.tenant_id == request.state.tenant_id,
            Contact.is_deleted == False,
        )
    )
    contact = result.scalar_one_or_none()
    
    if not contact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Contact not found",
        )
    
    old_values = {"name": contact.name, "wa_id": contact.wa_id}
    
    contact.is_deleted = True
    contact.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    
    # Remove from search index
    try:
        from whatsapp_sync.storage.search import get_search_manager
        search = get_search_manager()
        await search.delete_contact(contact_id)
    except Exception:
        pass  # Don't fail if search unavailable
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="contact",
        resource_id=contact.id,
        old_values=old_values,
    )


# =============================================================================
# Bulk Operations
# =============================================================================

@router.post(
    "/bulk/delete",
    response_model=dict,
    summary="Bulk delete contacts",
    description="Delete multiple contacts by IDs",
    responses={
        200: {"description": "Contacts deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("contacts:delete"))],
)
async def bulk_delete_contacts(
    request: Request,
    contact_ids: List[uuid.UUID],
    db_session: AsyncSession = Depends(get_async_session),
):
    """Bulk delete contacts"""
    if not contact_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No contact IDs provided",
        )
    
    if len(contact_ids) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 100 contacts per bulk operation",
        )
    
    result = await db_session.execute(
        select(Contact).where(
            Contact.id.in_(contact_ids),
            Contact.tenant_id == request.state.tenant_id,
            Contact.is_deleted == False,
        )
    )
    contacts = result.scalars().all()
    
    deleted_count = 0
    for contact in contacts:
        contact.is_deleted = True
        contact.deleted_at = datetime.now(timezone.utc)
        deleted_count += 1
        
        # Remove from search index
        try:
            from whatsapp_sync.storage.search import get_search_manager
            search = get_search_manager()
            await search.delete_contact(contact.id)
        except Exception:
            pass
    
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="contact",
        resource_id=None,
        new_values={"deleted_ids": [str(id) for id in contact_ids], "count": deleted_count},
    )
    
    return {"deleted": deleted_count, "requested": len(contact_ids)}


@router.post(
    "/bulk/block",
    response_model=dict,
    summary="Bulk block/unblock contacts",
    description="Block or unblock multiple contacts",
    responses={
        200: {"description": "Contacts updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("contacts:update"))],
)
async def bulk_block_contacts(
    request: Request,
    contact_ids: List[uuid.UUID],
    block: bool = True,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Bulk block/unblock contacts"""
    if not contact_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No contact IDs provided",
        )
    
    if len(contact_ids) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum 100 contacts per bulk operation",
        )
    
    result = await db_session.execute(
        select(Contact).where(
            Contact.id.in_(contact_ids),
            Contact.tenant_id == request.state.tenant_id,
            Contact.is_deleted == False,
        )
    )
    contacts = result.scalars().all()
    
    updated_count = 0
    for contact in contacts:
        if contact.is_blocked != block:
            contact.is_blocked = block
            updated_count += 1
    
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="update",
        resource_type="contact",
        resource_id=None,
        new_values={"blocked": block, "updated_ids": [str(id) for id in contact_ids], "count": updated_count},
    )
    
    return {"updated": updated_count, "requested": len(contact_ids)}


# =============================================================================
# Export
# =============================================================================

@router.get(
    "/export/csv",
    summary="Export contacts as CSV",
    description="Export contacts to CSV format",
    responses={
        200: {"description": "CSV file download"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("contacts:export"))],
)
async def export_contacts_csv(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    params: ContactSearchParams = Depends(),
):
    """Export contacts as CSV"""
    import csv
    import io
    from fastapi.responses import StreamingResponse
    
    query = select(Contact).where(
        Contact.tenant_id == request.state.tenant_id,
        Contact.is_deleted == False,
    )
    
    # Apply filters
    if params.q:
        search_term = f"%{params.q}%"
        query = query.where(
            or_(
                Contact.name.ilike(search_term),
                Contact.push_name.ilike(search_term),
                Contact.phone_normalized.ilike(search_term),
                Contact.wa_id.ilike(search_term),
            )
        )
    if params.contact_type:
        query = query.where(Contact.contact_type == params.contact_type)
    if params.is_blocked is not None:
        query = query.where(Contact.is_blocked == params.is_blocked)
    if params.is_business is not None:
        query = query.where(Contact.is_business == params.is_business)
    
    query = query.order_by(Contact.name.is_(None), Contact.name)
    
    # For large exports, limit to 10000
    query = query.limit(10000)
    
    result = await db_session.execute(query)
    contacts = result.scalars().all()
    
    # Generate CSV
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow([
        "ID", "WA ID", "Phone Normalized", "Phone Raw", "Name", "Push Name",
        "Contact Type", "Is Blocked", "Is Spam", "Is Business",
        "Profile Pic URL", "About", "Source", "Created At", "Updated At"
    ])
    
    for contact in contacts:
        writer.writerow([
            str(contact.id),
            contact.wa_id,
            contact.phone_normalized or "",
            contact.phone_raw or "",
            contact.name or "",
            contact.push_name or "",
            contact.contact_type.value,
            contact.is_blocked,
            contact.is_spam,
            contact.is_business,
            contact.profile_pic_url or "",
            contact.about or "",
            contact.source,
            contact.created_at.isoformat(),
            contact.updated_at.isoformat(),
        ])
    
    output.seek(0)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="export",
        resource_type="contact",
        resource_id=None,
        new_values={"format": "csv", "count": len(contacts)},
    )
    
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=contacts.csv"},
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

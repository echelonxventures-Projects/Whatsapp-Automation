"""
Media management routes - upload/download, presigned URLs, metadata
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    ErrorResponse,
    MediaResponse,
    MediaUploadResponse,
    PaginatedResponse,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import Media, MessageType
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.storage.object_storage import get_object_storage
from whatsapp_sync.security import require_permission

router = APIRouter()

# =============================================================================
# Media Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[MediaResponse],
    summary="List media files",
    description="List media files with pagination and filtering",
    responses={
        200: {"description": "List of media files"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("media:read"))],
)
async def list_media(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    media_type: Optional[MessageType] = None,
    mime_type: Optional[str] = None,
    sort: str = Query("created_at:desc", pattern="^(created_at|file_size|filename):(asc|desc)$"),
):
    """List media files with pagination and filtering"""
    query = select(Media).where(
        Media.tenant_id == request.state.tenant_id,
        Media.is_deleted == False,
    )
    
    if media_type:
        query = query.where(Media.media_type == media_type)
    if mime_type:
        query = query.where(Media.mime_type.ilike(f"%{mime_type}%"))
    
    sort_field, sort_dir = sort.split(":")
    sort_column = getattr(Media, sort_field, Media.created_at)
    if sort_dir == "desc":
        query = query.order_by(sort_column.desc())
    else:
        query = query.order_by(sort_column.asc())
    
    count_query = select(func.count()).select_from(query.subquery())
    total = await db_session.scalar(count_query)
    
    query = query.limit(limit).offset(offset)
    result = await db_session.execute(query)
    media_items = result.scalars().all()
    
    return PaginatedResponse(
        items=[MediaResponse.model_validate(m) for m in media_items],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.get(
    "/{media_id}",
    response_model=MediaResponse,
    summary="Get media metadata",
    description="Get metadata for a specific media file",
    responses={
        200: {"description": "Media metadata"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Media not found"},
    },
    dependencies=[Depends(require_permission("media:read"))],
)
async def get_media(
    request: Request,
    media_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get media metadata by ID"""
    result = await db_session.execute(
        select(Media).where(
            Media.id == media_id,
            Media.tenant_id == request.state.tenant_id,
            Media.is_deleted == False,
        )
    )
    media = result.scalar_one_or_none()
    
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found",
        )
    
    return MediaResponse.model_validate(media)


@router.post(
    "/upload",
    response_model=MediaUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload media file",
    description="Upload a media file and create metadata record",
    responses={
        201: {"description": "Media uploaded successfully"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        413: {"model": ErrorResponse, "description": "File too large"},
    },
    dependencies=[Depends(require_permission("media:create"))],
)
async def upload_media(
    request: Request,
    file: UploadFile = File(...),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Upload a media file"""
    settings = get_settings()
    
    # Validate file size
    max_size = settings.max_media_size_mb * 1024 * 1024
    content = await file.read()
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large. Maximum size: {settings.max_media_size_mb}MB",
        )
    
    # Validate MIME type
    allowed_types = settings.allowed_media_types.split(",")
    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not allowed. Allowed: {', '.join(allowed_types)}",
        )
    
    # Determine media type from MIME type
    mime_to_type = {
        "image/jpeg": MessageType.IMAGE,
        "image/png": MessageType.IMAGE,
        "image/gif": MessageType.IMAGE,
        "image/webp": MessageType.IMAGE,
        "video/mp4": MessageType.VIDEO,
        "video/webm": MessageType.VIDEO,
        "audio/mpeg": MessageType.AUDIO,
        "audio/ogg": MessageType.AUDIO,
        "audio/wav": MessageType.AUDIO,
        "application/pdf": MessageType.DOCUMENT,
        "application/msword": MessageType.DOCUMENT,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": MessageType.DOCUMENT,
    }
    media_type = mime_to_type.get(file.content_type, MessageType.DOCUMENT)
    
    # Calculate SHA256
    import hashlib
    sha256_hash = hashlib.sha256(content).hexdigest()
    
    # Check for duplicate
    result = await db_session.execute(
        select(Media).where(
            Media.tenant_id == request.state.tenant_id,
            Media.sha256_hash == sha256_hash,
            Media.is_deleted == False,
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        return MediaUploadResponse(
            media=MediaResponse.model_validate(existing),
            upload_url=None,
        )
    
    # Upload to object storage
    storage = get_object_storage()
    storage_path, storage_key = await storage.put_media(
        tenant_id=str(request.state.tenant_id),
        media_id=str(uuid.uuid4()),
        filename=file.filename or "unknown",
        content=content,
        content_type=file.content_type,
    )
    
    # Create media record
    media = Media(
        tenant_id=request.state.tenant_id,
        filename=file.filename,
        mime_type=file.content_type,
        media_type=media_type,
        file_size=len(content),
        sha256_hash=sha256_hash,
        storage_path=storage_path,
        storage_bucket=settings.s3_bucket,
        storage_provider=settings.storage_type,
        is_processed=True,
    )
    db_session.add(media)
    await db_session.commit()
    await db_session.refresh(media)
    
    # Generate presigned download URL
    download_url = await storage.get_media_url(storage_key, expiration=3600)
    
    # Update media with download URL
    media.download_url = download_url
    media.download_url_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="create",
        resource_type="media",
        resource_id=media.id,
        new_values={
            "filename": media.filename,
            "mime_type": media.mime_type,
            "file_size": media.file_size,
            "sha256_hash": media.sha256_hash,
        },
    )
    
    return MediaUploadResponse(
        media=MediaResponse.model_validate(media),
        upload_url=None,
    )


@router.get(
    "/{media_id}/download",
    summary="Download media file",
    description="Download a media file via presigned URL or direct stream",
    responses={
        200: {"description": "File download"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Media not found"},
    },
    dependencies=[Depends(require_permission("media:read"))],
)
async def download_media(
    request: Request,
    media_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Download media file"""
    result = await db_session.execute(
        select(Media).where(
            Media.id == media_id,
            Media.tenant_id == request.state.tenant_id,
            Media.is_deleted == False,
        )
    )
    media = result.scalar_one_or_none()
    
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found",
        )
    
    storage = get_object_storage()
    
    # Generate fresh presigned URL
    download_url = await storage.get_media_url(
        media.storage_path.replace(f"s3://{settings.s3_bucket}/", ""),
        expiration=3600,
    )
    
    if download_url:
        # Redirect to presigned URL
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url=download_url)
    
    # Fallback: stream from storage
    file_stream = await storage.storage.get_object_stream(
        media.storage_path.replace(f"s3://{settings.s3_bucket}/", "")
    )
    
    if not file_stream:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found in storage",
        )
    
    return StreamingResponse(
        file_stream,
        media_type=media.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{media.filename or "download"}"',
            "Content-Length": str(media.file_size),
        },
    )


@router.post(
    "/{media_id}/presigned-url",
    response_model=dict,
    summary="Get presigned URL",
    description="Generate a presigned URL for downloading or uploading media",
    responses={
        200: {"description": "Presigned URL"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Media not found"},
    },
    dependencies=[Depends(require_permission("media:read"))],
)
async def get_presigned_url(
    request: Request,
    media_id: uuid.UUID,
    method: str = Query("GET", pattern="^(GET|PUT)$"),
    expiration: int = Query(3600, ge=60, le=86400),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Generate presigned URL for media access"""
    result = await db_session.execute(
        select(Media).where(
            Media.id == media_id,
            Media.tenant_id == request.state.tenant_id,
            Media.is_deleted == False,
        )
    )
    media = result.scalar_one_or_none()
    
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found",
        )
    
    storage = get_object_storage()
    storage_key = media.storage_path.replace(f"s3://{settings.s3_bucket}/", "")
    
    url = await storage.storage.get_presigned_url(storage_key, expiration=expiration, method=method)
    
    if not url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate presigned URL",
        )
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="read",
        resource_type="media",
        resource_id=media.id,
        new_values={"action": "presigned_url", "method": method},
    )
    
    return {"url": url, "expires_in": expiration, "method": method}


@router.delete(
    "/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete media",
    description="Soft delete a media file",
    responses={
        204: {"description": "Media deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "Media not found"},
    },
    dependencies=[Depends(require_permission("media:delete"))],
)
async def delete_media(
    request: Request,
    media_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete media"""
    result = await db_session.execute(
        select(Media).where(
            Media.id == media_id,
            Media.tenant_id == request.state.tenant_id,
            Media.is_deleted == False,
        )
    )
    media = result.scalar_one_or_none()
    
    if not media:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Media not found",
        )
    
    # Check if media is referenced by messages
    msg_result = await db_session.execute(
        select(func.count(Message.id)).where(Message.media_id == media_id)
    )
    if msg_result.scalar() > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete media referenced by messages",
        )
    
    old_values = {"filename": media.filename, "sha256_hash": media.sha256_hash}
    
    # Delete from object storage
    storage = get_object_storage()
    storage_key = media.storage_path.replace(f"s3://{settings.s3_bucket}/", "")
    await storage.delete_media(storage_key)
    
    media.is_deleted = True
    media.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        action="delete",
        resource_type="media",
        resource_id=media.id,
        old_values=old_values,
    )


# =============================================================================
# Helpers
# =============================================================================

from datetime import timedelta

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

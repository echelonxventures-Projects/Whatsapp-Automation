"""
User management routes - CRUD, profile, preferences with RBAC
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    ErrorResponse,
    PaginatedResponse,
    UserCreate,
    UserResponse,
    UserUpdate,
)
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import User
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import hash_password, require_permission, require_role

router = APIRouter()

# =============================================================================
# Dependencies
# =============================================================================

async def get_tenant_users_query(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Build base query for tenant-scoped users"""
    if not hasattr(request.state, "tenant_id") or request.state.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required",
        )
    return select(User).where(User.tenant_id == request.state.tenant_id)


# =============================================================================
# User CRUD Routes
# =============================================================================

@router.get(
    "",
    response_model=PaginatedResponse[UserResponse],
    summary="List users",
    description="List all users in the tenant with pagination and filtering",
    responses={
        200: {"description": "List of users"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("users:read"))],
)
async def list_users(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    is_active: Optional[bool] = None,
    is_superuser: Optional[bool] = None,
    search: Optional[str] = None,
    sort: str = Query("created_at:desc", pattern="^(email|username|full_name|created_at|last_login_at):(asc|desc)$"),
):
    """List users with pagination, filtering, and sorting"""
    query = select(User).where(User.tenant_id == request.state.tenant_id)
    
    # Filters
    if is_active is not None:
        query = query.where(User.is_active == is_active)
    if is_superuser is not None:
        query = query.where(User.is_superuser == is_superuser)
    if search:
        query = query.where(
            (User.email.ilike(f"%{search}%")) |
            (User.username.ilike(f"%{search}%")) |
            (User.full_name.ilike(f"%{search}%"))
        )
    
    # Sorting
    sort_field, sort_dir = sort.split(":")
    sort_column = getattr(User, sort_field, User.created_at)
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
    users = result.scalars().all()
    
    return PaginatedResponse(
        items=[UserResponse.model_validate(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + limit) < total,
    )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create user",
    description="Create a new user in the tenant (admin only)",
    responses={
        201: {"description": "User created"},
        400: {"model": ErrorResponse, "description": "Email/username already exists"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
    dependencies=[Depends(require_permission("users:create"))],
)
async def create_user(
    request: Request,
    user_data: UserCreate,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Create a new user (admin only)"""
    # Check for existing user
    result = await db_session.execute(
        select(User).where(
            User.tenant_id == request.state.tenant_id,
            (User.email == user_data.email) | (User.username == user_data.username),
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or username already registered",
        )
    
    # Get current user for audit
    current_user = request.state.user if hasattr(request.state, "user") else None
    
    user = User(
        tenant_id=request.state.tenant_id,
        email=user_data.email,
        username=user_data.username,
        full_name=user_data.full_name,
        password_hash=hash_password(user_data.password),
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=current_user,
        action="create",
        resource_type="user",
        resource_id=user.id,
        new_values={"email": user.email, "username": user.username, "full_name": user.full_name},
    )
    
    return UserResponse.model_validate(user)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get user",
    description="Get a specific user by ID",
    responses={
        200: {"description": "User details"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    dependencies=[Depends(require_permission("users:read"))],
)
async def get_user(
    request: Request,
    user_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get user by ID"""
    result = await db_session.execute(
        select(User).where(
            User.id == user_id,
            User.tenant_id == request.state.tenant_id,
        )
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    return UserResponse.model_validate(user)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    summary="Update user",
    description="Update a user's profile and settings",
    responses={
        200: {"description": "User updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    dependencies=[Depends(require_permission("users:update"))],
)
async def update_user(
    request: Request,
    user_id: uuid.UUID,
    user_update: UserUpdate,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Update user"""
    result = await db_session.execute(
        select(User).where(
            User.id == user_id,
            User.tenant_id == request.state.tenant_id,
        )
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    # Track changes for audit
    update_data = user_update.model_dump(exclude_unset=True)
    old_values = {k: getattr(user, k) for k in update_data.keys()}
    
    # Handle password separately
    if "password" in update_data:
        update_data["password_hash"] = hash_password(update_data.pop("password"))
    
    for field, value in update_data.items():
        setattr(user, field, value)
    
    await db_session.commit()
    await db_session.refresh(user)
    
    # Audit log
    current_user = request.state.user if hasattr(request.state, "user") else None
    await _audit_log(
        session=db_session,
        request=request,
        user=current_user,
        action="update",
        resource_type="user",
        resource_id=user.id,
        old_values=old_values,
        new_values=update_data,
    )
    
    return UserResponse.model_validate(user)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete user",
    description="Soft delete a user (admin only)",
    responses={
        204: {"description": "User deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    dependencies=[Depends(require_role("admin"))],
)
async def delete_user(
    request: Request,
    user_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Soft delete user"""
    result = await db_session.execute(
        select(User).where(
            User.id == user_id,
            User.tenant_id == request.state.tenant_id,
        )
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    # Prevent self-deletion
    current_user = request.state.user if hasattr(request.state, "user") else None
    if current_user and current_user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete yourself",
        )
    
    old_values = {"email": user.email, "username": user.username}
    
    user.is_deleted = True
    user.deleted_at = datetime.now(timezone.utc)
    user.is_active = False
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=current_user,
        action="delete",
        resource_type="user",
        resource_id=user.id,
        old_values=old_values,
    )


# =============================================================================
# User Preferences
# =============================================================================

@router.get(
    "/{user_id}/preferences",
    response_model=dict,
    summary="Get user preferences",
    description="Get a user's preferences and settings",
    responses={
        200: {"description": "User preferences"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    dependencies=[Depends(require_permission("users:read"))],
)
async def get_user_preferences(
    request: Request,
    user_id: uuid.UUID,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Get user preferences"""
    result = await db_session.execute(
        select(User).where(
            User.id == user_id,
            User.tenant_id == request.state.tenant_id,
        )
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    return user.preferences


@router.patch(
    "/{user_id}/preferences",
    response_model=dict,
    summary="Update user preferences",
    description="Update a user's preferences",
    responses={
        200: {"description": "Preferences updated"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    dependencies=[Depends(require_permission("users:update"))],
)
async def update_user_preferences(
    request: Request,
    user_id: uuid.UUID,
    preferences: dict,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Update user preferences"""
    result = await db_session.execute(
        select(User).where(
            User.id == user_id,
            User.tenant_id == request.state.tenant_id,
        )
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    old_preferences = user.preferences.copy()
    user.preferences = {**user.preferences, **preferences}
    await db_session.commit()
    
    # Audit log
    current_user = request.state.user if hasattr(request.state, "user") else None
    await _audit_log(
        session=db_session,
        request=request,
        user=current_user,
        action="update",
        resource_type="user",
        resource_id=user.id,
        old_values={"preferences": old_preferences},
        new_values={"preferences": user.preferences},
    )
    
    return user.preferences


# =============================================================================
# Helpers
# =============================================================================

async def _audit_log(
    session: AsyncSession,
    request: Request,
    user: Optional[User],
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
    old_values: dict = None,
    new_values: dict = None,
):
    """Create audit log entry"""
    from whatsapp_sync.domain.models import AuditLog
    
    try:
        audit = AuditLog(
            tenant_id=request.state.tenant_id,
            user_id=user.id if user else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            old_values=old_values or {},
            new_values=new_values or {},
            changed_fields=list((new_values or {}).keys()),
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("User-Agent"),
            endpoint=str(request.url.path),
            method=request.method,
            correlation_id=getattr(request.state, "correlation_id", None),
        )
        session.add(audit)
        await session.commit()
    except Exception:
        # Don't fail the request if audit logging fails
        pass

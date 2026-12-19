"""
Authentication routes - Login, logout, token refresh, API key management, user registration
"""

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.api.schemas import (
    APIKeyCreate,
    APIKeyResponse,
    APIKeyWithSecret,
    ErrorResponse,
    LoginRequest,
    TokenRefreshRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    UserWithToken,
)
from whatsapp_sync.api.middleware import CorrelationIdMiddleware
from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import APIKey, Session, User
from whatsapp_sync.storage.database import get_async_session
from whatsapp_sync.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    verify_password,
)

router = APIRouter()

security = HTTPBearer(auto_error=False)

# =============================================================================
# Dependencies
# =============================================================================

async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    session: AsyncSession = Depends(get_async_session),
) -> User:
    """Get current authenticated user from JWT token"""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    try:
        payload = decode_token(credentials.credentials)
        user_id = uuid.UUID(payload.get("sub"))
        token_type = payload.get("type")
        
        if token_type != "access":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    
    result = await session.execute(
        select(User).where(User.id == user_id, User.is_active == True)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    
    return user


async def get_current_user_optional(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    session: AsyncSession = Depends(get_async_session),
) -> Optional[User]:
    """Get current user if authenticated, otherwise None"""
    if not credentials:
        return None
    
    try:
        return await get_current_user(request, credentials, session)
    except HTTPException:
        return None


def require_tenant_access(user: User = Depends(get_current_user)) -> User:
    """Ensure user has access to the tenant"""
    if not hasattr(request.state, "tenant_id") or request.state.tenant_id is None:
        return user
    
    if user.tenant_id != request.state.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: tenant mismatch",
        )
    return user


# =============================================================================
# Auth Routes
# =============================================================================

@router.post(
    "/login",
    response_model=UserWithToken,
    summary="User login",
    description="Authenticate user and return access/refresh tokens",
    responses={
        200: {"description": "Successful login"},
        401: {"model": ErrorResponse, "description": "Invalid credentials"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
)
async def login(
    request: Request,
    login_data: LoginRequest,
    session: AsyncSession = Depends(get_async_session),
):
    """Authenticate user and issue JWT tokens"""
    settings = get_settings()
    
    # Build query - if tenant_id provided, filter by tenant
    query = select(User).where(
        User.email == login_data.email,
        User.is_active == True,
    )
    
    if login_data.tenant_id:
        query = query.where(User.tenant_id == login_data.tenant_id)
    elif hasattr(request.state, "tenant_id") and request.state.tenant_id:
        query = query.where(User.tenant_id == request.state.tenant_id)
    
    result = await session.execute(query)
    user = result.scalar_one_or_none()
    
    if not user or not verify_password(login_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    # Update last login
    user.last_login_at = datetime.now(timezone.utc)
    await session.commit()
    
    # Create session
    refresh_token = create_refresh_token(user.id)
    refresh_token_hash = hash_token(refresh_token)
    access_token = create_access_token(user.id)
    access_token_hash = hash_token(access_token)
    
    expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    
    user_session = Session(
        user_id=user.id,
        token_hash=access_token_hash,
        refresh_token_hash=refresh_token_hash,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
        expires_at=expires_at,
    )
    session.add(user_session)
    await session.commit()
    
    # Audit log
    await _audit_log(
        session=session,
        request=request,
        user=user,
        action="login",
        resource_type="user",
        resource_id=user.id,
        new_values={"last_login_at": user.last_login_at.isoformat()},
    )
    
    return UserWithToken(
        **UserResponse.model_validate(user).model_dump(),
        access_token=access_token,
        refresh_token=refresh_token,
    )


@router.post(
    "/logout",
    response_model=dict,
    summary="User logout",
    description="Revoke current session and refresh token",
    responses={
        200: {"description": "Successfully logged out"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
    },
)
async def logout(
    request: Request,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    """Logout user and revoke session"""
    # Find and revoke the session
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        token_hash = hash_token(token)
        
        result = await session.execute(
            select(Session).where(Session.token_hash == token_hash)
        )
        user_session = result.scalar_one_or_none()
        
        if user_session:
            user_session.revoked_at = datetime.now(timezone.utc)
            await session.commit()
    
    # Audit log
    await _audit_log(
        session=session,
        request=request,
        user=user,
        action="logout",
        resource_type="user",
        resource_id=user.id,
    )
    
    return {"detail": "Successfully logged out"}


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access token",
    description="Get new access token using refresh token",
    responses={
        200: {"description": "Token refreshed"},
        401: {"model": ErrorResponse, "description": "Invalid or expired refresh token"},
    },
)
async def refresh_token(
    request: Request,
    token_data: TokenRefreshRequest,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Refresh access token using refresh token"""
    settings = get_settings()
    
    try:
        payload = decode_token(token_data.refresh_token)
        user_id = uuid.UUID(payload.get("sub"))
        token_type = payload.get("type")
        
        if token_type != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )
    
    # Verify session exists and is valid
    refresh_token_hash = hash_token(token_data.refresh_token)
    result = await db_session.execute(
        select(Session).where(
            Session.refresh_token_hash == refresh_token_hash,
            Session.user_id == user_id,
            Session.revoked_at.is_(None),
            Session.expires_at > datetime.now(timezone.utc),
        )
    )
    user_session = result.scalar_one_or_none()
    
    if not user_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session not found or expired",
        )
    
    # Create new tokens
    new_access_token = create_access_token(user_id)
    new_refresh_token = create_refresh_token(user_id)
    
    new_access_hash = hash_token(new_access_token)
    new_refresh_hash = hash_token(new_refresh_token)
    
    # Update session
    user_session.token_hash = new_access_hash
    user_session.refresh_token_hash = new_refresh_hash
    user_session.expires_at = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    
    await db_session.commit()
    
    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post(
    "/register",
    response_model=UserWithToken,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="Create a new user account (requires tenant context)",
    responses={
        201: {"description": "User created successfully"},
        400: {"model": ErrorResponse, "description": "Email/username already exists"},
        422: {"model": ErrorResponse, "description": "Validation error"},
    },
)
async def register(
    request: Request,
    user_data: UserCreate,
    db_session: AsyncSession = Depends(get_async_session),
):
    """Register a new user"""
    # Check if tenant is resolved
    if not hasattr(request.state, "tenant_id") or request.state.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required for registration",
        )
    
    tenant_id = request.state.tenant_id
    
    # Check for existing user
    result = await db_session.execute(
        select(User).where(
            User.tenant_id == tenant_id,
            (User.email == user_data.email) | (User.username == user_data.username),
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or username already registered",
        )
    
    # Create user
    user = User(
        tenant_id=tenant_id,
        email=user_data.email,
        username=user_data.username,
        full_name=user_data.full_name,
        password_hash=hash_password(user_data.password),
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    
    # Create initial session
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    
    access_hash = hash_token(access_token)
    refresh_hash = hash_token(refresh_token)
    
    settings = get_settings()
    user_session = Session(
        user_id=user.id,
        token_hash=access_hash,
        refresh_token_hash=refresh_hash,
        user_agent=request.headers.get("User-Agent"),
        ip_address=request.client.host if request.client else None,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    )
    db_session.add(user_session)
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=user,
        action="create",
        resource_type="user",
        resource_id=user.id,
        new_values={"email": user.email, "username": user.username},
    )
    
    return UserWithToken(
        **UserResponse.model_validate(user).model_dump(),
        access_token=access_token,
        refresh_token=refresh_token,
    )


# =============================================================================
# API Key Management
# =============================================================================

@router.post(
    "/api-keys",
    response_model=APIKeyWithSecret,
    status_code=status.HTTP_201_CREATED,
    summary="Create API key",
    description="Create a new API key for programmatic access",
    responses={
        201: {"description": "API key created"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions"},
    },
)
async def create_api_key(
    request: Request,
    api_key_data: APIKeyCreate,
    user: User = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Create a new API key"""
    # Generate API key
    key_secret = secrets.token_urlsafe(32)
    key_prefix = key_secret[:8]
    key_hash = hash_token(key_secret)
    
    expires_at = None
    if api_key_data.expires_in_days:
        expires_at = datetime.now(timezone.utc) + timedelta(days=api_key_data.expires_in_days)
    
    api_key = APIKey(
        tenant_id=user.tenant_id,
        user_id=user.id,
        name=api_key_data.name,
        key_prefix=key_prefix,
        key_hash=key_hash,
        scopes=api_key_data.scopes,
        expires_at=expires_at,
    )
    db_session.add(api_key)
    await db_session.commit()
    await db_session.refresh(api_key)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=user,
        action="create",
        resource_type="api_key",
        resource_id=api_key.id,
        new_values={"name": api_key.name, "scopes": api_key.scopes},
    )
    
    return APIKeyWithSecret(
        **APIKeyResponse.model_validate(api_key).model_dump(),
        key=key_secret,
    )


@router.get(
    "/api-keys",
    response_model=list[APIKeyResponse],
    summary="List API keys",
    description="List all API keys for the current user",
    responses={
        200: {"description": "List of API keys"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
    },
)
async def list_api_keys(
    user: User = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_async_session),
):
    """List user's API keys"""
    result = await db_session.execute(
        select(APIKey).where(
            APIKey.user_id == user.id,
            APIKey.is_deleted == False,
        ).order_by(APIKey.created_at.desc())
    )
    api_keys = result.scalars().all()
    return [APIKeyResponse.model_validate(key) for key in api_keys]


@router.delete(
    "/api-keys/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete API key",
    description="Revoke an API key",
    responses={
        204: {"description": "API key deleted"},
        401: {"model": ErrorResponse, "description": "Not authenticated"},
        404: {"model": ErrorResponse, "description": "API key not found"},
    },
)
async def delete_api_key(
    request: Request,
    key_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Revoke an API key"""
    result = await db_session.execute(
        select(APIKey).where(
            APIKey.id == key_id,
            APIKey.user_id == user.id,
        )
    )
    api_key = result.scalar_one_or_none()
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )
    
    api_key.is_deleted = True
    api_key.deleted_at = datetime.now(timezone.utc)
    await db_session.commit()
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=user,
        action="delete",
        resource_type="api_key",
        resource_id=api_key.id,
        old_values={"name": api_key.name},
    )


# =============================================================================
# Helpers
# =============================================================================

async def _audit_log(
    session: AsyncSession,
    request: Request,
    user: User,
    action: str,
    resource_type: str,
    resource_id: uuid.UUID,
    old_values: dict = None,
    new_values: dict = None,
):
    """Create audit log entry"""
    from whatsapp_sync.domain.models import AuditLog, AuditAction
    
    try:
        audit = AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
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


# =============================================================================
# User Profile (read-only)
# =============================================================================

@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
    description="Get the profile of the currently authenticated user",
)
async def get_current_user_profile(
    user: User = Depends(get_current_user),
):
    """Get current user's profile"""
    return UserResponse.model_validate(user)


@router.patch(
    "/me",
    response_model=UserResponse,
    summary="Update current user profile",
    description="Update the profile of the currently authenticated user",
)
async def update_current_user_profile(
    request: Request,
    user_update: dict,  # Using dict to allow partial updates
    user: User = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_async_session),
):
    """Update current user's profile"""
    # Only allow certain fields to be updated
    allowed_fields = {"full_name", "preferences", "timezone", "locale"}
    update_data = {k: v for k, v in user_update.items() if k in allowed_fields}
    
    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No valid fields to update",
        )
    
    old_values = {k: getattr(user, k) for k in update_data.keys()}
    
    for field, value in update_data.items():
        setattr(user, field, value)
    
    await db_session.commit()
    await db_session.refresh(user)
    
    # Audit log
    await _audit_log(
        session=db_session,
        request=request,
        user=user,
        action="update",
        resource_type="user",
        resource_id=user.id,
        old_values=old_values,
        new_values=update_data,
    )
    
    return UserResponse.model_validate(user)

"""
Security utilities - Password hashing, JWT tokens, RBAC
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Callable

import jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import User, APIKey, Session
from whatsapp_sync.storage.database import get_async_session

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a password"""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against its hash"""
    return pwd_context.verify(plain_password, hashed_password)


def hash_token(token: str) -> str:
    """Hash a token for storage"""
    return hashlib.sha256(token.encode()).hexdigest()


# JWT settings
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30
REFRESH_TOKEN_EXPIRE_DAYS = 30


def create_access_token(user_id: uuid.UUID, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT access token"""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    
    to_encode = {
        "sub": str(user_id),
        "type": "access",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=ALGORITHM)


def create_refresh_token(user_id: uuid.UUID, expires_delta: Optional[timedelta] = None) -> str:
    """Create JWT refresh token"""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(days=settings.refresh_token_expire_days))
    
    to_encode = {
        "sub": str(user_id),
        "type": "refresh",
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    """Decode and validate JWT token"""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


# =============================================================================
# RBAC Dependencies
# =============================================================================

# Permission definitions
PERMISSIONS = {
    # User permissions
    "users:read": ["admin", "user"],
    "users:create": ["admin"],
    "users:update": ["admin", "user"],  # user can update own profile
    "users:delete": ["admin"],
    "users:export": ["admin"],
    
    # Contact permissions
    "contacts:read": ["admin", "user"],
    "contacts:create": ["admin", "user"],
    "contacts:update": ["admin", "user"],
    "contacts:delete": ["admin", "user"],
    "contacts:export": ["admin", "user"],
    
    # Chat permissions
    "chats:read": ["admin", "user"],
    "chats:create": ["admin", "user"],
    "chats:update": ["admin", "user"],
    "chats:delete": ["admin", "user"],
    "chats:export": ["admin", "user"],
    
    # Message permissions
    "messages:read": ["admin", "user"],
    "messages:create": ["admin", "user"],
    "messages:update": ["admin", "user"],
    "messages:delete": ["admin", "user"],
    "messages:export": ["admin", "user"],
    
    # Media permissions
    "media:read": ["admin", "user"],
    "media:create": ["admin", "user"],
    "media:update": ["admin", "user"],
    "media:delete": ["admin", "user"],
    
    # Ingestion permissions
    "ingestion:read": ["admin", "user"],
    "ingestion:create": ["admin"],
    "ingestion:update": ["admin"],
    "ingestion:delete": ["admin"],
    "ingestion:trigger": ["admin", "user"],
    
    # Search permissions
    "search:read": ["admin", "user"],
    
    # Stats permissions
    "stats:read": ["admin", "user"],
    
    # Audit permissions
    "audit:read": ["admin"],
    
    # Admin permissions
    "admin:all": ["admin"],
}


def has_permission(user: User, permission: str) -> bool:
    """Check if user has a specific permission"""
    if user.is_superuser:
        return True
    
    # Get user's role (simplified - in production would be more complex)
    role = "admin" if user.is_superuser else "user"
    
    allowed_roles = PERMISSIONS.get(permission, [])
    return role in allowed_roles


def require_permission(permission: str) -> Callable:
    """FastAPI dependency to require a specific permission"""
    async def permission_checker(
        request: Request,
        user: User = Depends(get_current_user),
    ) -> User:
        if not has_permission(user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission} required",
            )
        return user
    
    return permission_checker


def require_role(role: str) -> Callable:
    """FastAPI dependency to require a specific role"""
    async def role_checker(
        request: Request,
        user: User = Depends(get_current_user),
    ) -> User:
        user_role = "admin" if user.is_superuser else "user"
        
        # Role hierarchy: admin > user
        role_hierarchy = {"admin": 2, "user": 1}
        user_level = role_hierarchy.get(user_role, 0)
        required_level = role_hierarchy.get(role, 0)
        
        if user_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' required",
            )
        return user
    
    return role_checker


# =============================================================================
# Current User Dependency
# =============================================================================

async def get_current_user(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
) -> User:
    """Get current authenticated user from JWT token or API key"""
    # Try Authorization header first
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header[7:]
        
        try:
            payload = decode_token(token)
            user_id = uuid.UUID(payload.get("sub"))
            token_type = payload.get("type")
            
            if token_type != "access":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid token type",
                )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token",
            )
        
        result = await db_session.execute(
            select(User).where(
                User.id == user_id,
                User.is_active == True,
                User.is_deleted == False,
            )
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )
        
        # Check tenant match
        if hasattr(request.state, "tenant_id") and request.state.tenant_id:
            if user.tenant_id != request.state.tenant_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tenant mismatch",
                )
        
        return user
    
    # Try API Key
    api_key_header = request.headers.get("X-API-Key")
    if api_key_header:
        key_hash = hash_token(api_key_header)
        result = await db_session.execute(
            select(APIKey).where(
                APIKey.key_hash == key_hash,
                APIKey.is_deleted == False,
            )
        )
        api_key = result.scalar_one_or_none()
        
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
            )
        
        # Check expiry
        if api_key.expires_at and api_key.expires_at < datetime.now(timezone.utc):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key expired",
            )
        
        # Update last used
        api_key.last_used_at = datetime.now(timezone.utc)
        await db_session.commit()
        
        # Get user
        result = await db_session.execute(
            select(User).where(
                User.id == api_key.user_id,
                User.is_active == True,
                User.is_deleted == False,
            )
        )
        user = result.scalar_one_or_none()
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key user not found",
            )
        
        # Check tenant match
        if hasattr(request.state, "tenant_id") and request.state.tenant_id:
            if user.tenant_id != request.state.tenant_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Tenant mismatch",
                )
        
        return user
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user_optional(
    request: Request,
    db_session: AsyncSession = Depends(get_async_session),
) -> Optional[User]:
    """Get current user if authenticated, otherwise None"""
    try:
        return await get_current_user(request, db_session)
    except HTTPException:
        return None


# Export
__all__ = [
    "hash_password",
    "verify_password",
    "hash_token",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "require_permission",
    "require_role",
    "get_current_user",
    "get_current_user_optional",
    "has_permission",
]

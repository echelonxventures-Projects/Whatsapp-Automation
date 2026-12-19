"""
Authentication & Authorization - JWT, OAuth2/OIDC, API Keys
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer, APIKeyHeader
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import User, APIKey, Session
from whatsapp_sync.storage.database import get_session


# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Security schemes
bearer_scheme = HTTPBearer(auto_error=False)
api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)


class AuthManager:
    """Manages authentication operations"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
    
    # =========================================================================
    # Password Hashing
    # =========================================================================
    
    def hash_password(self, password: str) -> str:
        return pwd_context.hash(password)
    
    def verify_password(self, plain: str, hashed: str) -> bool:
        return pwd_context.verify(plain, hashed)
    
    # =========================================================================
    # JWT Tokens
    # =========================================================================
    
    def create_access_token(
        self,
        user_id: UUID,
        tenant_id: UUID,
        scopes: list[str] = None,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create JWT access token"""
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                minutes=self.settings.jwt_access_token_expire_minutes
            )
        
        to_encode = {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "scopes": scopes or [],
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "access",
            "iss": self.settings.jwt_issuer,
            "aud": self.settings.jwt_audience,
        }
        
        # Use RS256 if we have private key, otherwise HS256
        algorithm = self.settings.jwt_algorithm
        secret = self.settings.secret_key
        
        return jwt.encode(to_encode, secret, algorithm=algorithm)
    
    def create_refresh_token(
        self,
        user_id: UUID,
        tenant_id: UUID,
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create JWT refresh token"""
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(
                days=self.settings.jwt_refresh_token_expire_days
            )
        
        to_encode = {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "refresh",
            "iss": self.settings.jwt_issuer,
            "aud": self.settings.jwt_audience,
        }
        
        return jwt.encode(to_encode, self.settings.secret_key, algorithm=self.settings.jwt_algorithm)
    
    def verify_token(self, token: str) -> Optional[dict]:
        """Verify and decode JWT token"""
        try:
            payload = jwt.decode(
                token,
                self.settings.secret_key,
                algorithms=[self.settings.jwt_algorithm],
                audience=self.settings.jwt_audience,
                issuer=self.settings.jwt_issuer,
            )
            return payload
        except JWTError:
            return None
    
    def decode_token_unsafe(self, token: str) -> Optional[dict]:
        """Decode token without verification (for debugging)"""
        try:
            return jwt.get_unverified_claims(token)
        except JWTError:
            return None
    
    # =========================================================================
    # API Keys
    # =========================================================================
    
    def generate_api_key(self) -> tuple[str, str]:
        """Generate API key and its hash"""
        # Format: wa_<random>
        key = f"{self.settings.api_key_prefix}{secrets.token_urlsafe(32)}"
        key_hash = self._hash_api_key(key)
        return key, key_hash
    
    def _hash_api_key(self, key: str) -> str:
        """Hash API key for storage"""
        import hashlib
        algorithm = self.settings.api_key_hash_algorithm
        if algorithm == "sha256":
            return hashlib.sha256(key.encode()).hexdigest()
        elif algorithm == "sha512":
            return hashlib.sha512(key.encode()).hexdigest()
        else:
            return hashlib.sha256(key.encode()).hexdigest()
    
    def verify_api_key(self, key: str, key_hash: str) -> bool:
        """Verify API key against hash"""
        return self._hash_api_key(key) == key_hash
    
    # =========================================================================
    # User Management
    # =========================================================================
    
    async def get_user_by_email(self, session: AsyncSession, email: str, tenant_id: UUID) -> Optional[User]:
        stmt = select(User).where(
            User.email == email,
            User.tenant_id == tenant_id,
            User.is_deleted == False,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_by_id(self, session: AsyncSession, user_id: UUID) -> Optional[User]:
        stmt = select(User).where(
            User.id == user_id,
            User.is_deleted == False,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()
    
    async def authenticate_user(
        self,
        session: AsyncSession,
        email: str,
        password: str,
        tenant_id: UUID,
    ) -> Optional[User]:
        user = await self.get_user_by_email(session, email, tenant_id)
        if not user or not user.password_hash:
            return None
        if not self.verify_password(password, user.password_hash):
            return None
        if not user.is_active:
            return None
        return user
    
    async def create_user(
        self,
        session: AsyncSession,
        email: str,
        username: str,
        password: str,
        tenant_id: UUID,
        full_name: Optional[str] = None,
    ) -> User:
        user = User(
            tenant_id=tenant_id,
            email=email,
            username=username,
            full_name=full_name,
            password_hash=self.hash_password(password),
            is_verified=True,
        )
        session.add(user)
        await session.flush()
        return user
    
    async def create_session(
        self,
        session: AsyncSession,
        user_id: UUID,
        access_token: str,
        refresh_token: str,
        user_agent: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> Session:
        access_hash = self._hash_api_key(access_token)
        refresh_hash = self._hash_api_key(refresh_token)
        
        db_session = Session(
            user_id=user_id,
            token_hash=access_hash,
            refresh_token_hash=refresh_hash,
            user_agent=user_agent,
            ip_address=ip_address,
            expires_at=datetime.now(timezone.utc) + timedelta(
                minutes=self.settings.jwt_access_token_expire_minutes
            ),
        )
        session.add(db_session)
        await session.flush()
        return db_session
    
    async def revoke_session(self, session: AsyncSession, refresh_token: str) -> bool:
        refresh_hash = self._hash_api_key(refresh_token)
        stmt = select(Session).where(Session.refresh_token_hash == refresh_hash)
        result = await session.execute(stmt)
        db_session = result.scalar_one_or_none()
        if db_session:
            db_session.revoked_at = datetime.now(timezone.utc)
            await session.flush()
            return True
        return False


# Global instance
_auth_manager: Optional[AuthManager] = None


def get_auth_manager() -> AuthManager:
    global _auth_manager
    if _auth_manager is None:
        _auth_manager = AuthManager()
    return _auth_manager


# =========================================================================
# FastAPI Dependencies
# =========================================================================

async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    api_key: Optional[str] = Depends(api_key_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    """Get current authenticated user from JWT or API Key"""
    auth = get_auth_manager()
    
    # Try JWT Bearer token first
    if credentials:
        payload = auth.verify_token(credentials.credentials)
        if payload and payload.get("type") == "access":
            user_id = UUID(payload["sub"])
            user = await auth.get_user_by_id(session, user_id)
            if user and user.is_active:
                request.state.user = user
                request.state.tenant_id = UUID(payload["tenant_id"])
                request.state.scopes = payload.get("scopes", [])
                return user
    
    # Try API Key
    if api_key:
        key_hash = auth._hash_api_key(api_key)
        stmt = select(APIKey).where(
            APIKey.key_hash == key_hash,
            APIKey.is_deleted == False,
        )
        result = await session.execute(stmt)
        api_key_obj = result.scalar_one_or_none()
        
        if api_key_obj and (not api_key_obj.expires_at or api_key_obj.expires_at > datetime.now(timezone.utc)):
            user = await auth.get_user_by_id(session, api_key_obj.user_id)
            if user and user.is_active:
                api_key_obj.last_used_at = datetime.now(timezone.utc)
                await session.flush()
                request.state.user = user
                request.state.tenant_id = api_key_obj.tenant_id
                request.state.scopes = api_key_obj.scopes
                request.state.api_key = api_key_obj
                return user
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get current active user (additional checks)"""
    if not current_user.is_active:
        raise HTTPException(status_code=403, detail="Inactive user")
    return current_user


async def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    api_key: Optional[str] = Depends(api_key_scheme),
    session: AsyncSession = Depends(get_session),
) -> Optional[User]:
    """Get current user if authenticated, otherwise None"""
    try:
        return await get_current_user(request, credentials, api_key, session)
    except HTTPException:
        return None


# Convenience functions
def create_access_token(
    user_id: UUID,
    tenant_id: UUID,
    scopes: list[str] = None,
    expires_delta: Optional[timedelta] = None,
) -> str:
    return get_auth_manager().create_access_token(user_id, tenant_id, scopes, expires_delta)


def create_refresh_token(
    user_id: UUID,
    tenant_id: UUID,
    expires_delta: Optional[timedelta] = None,
) -> str:
    return get_auth_manager().create_refresh_token(user_id, tenant_id, expires_delta)


def verify_token(token: str) -> Optional[dict]:
    return get_auth_manager().verify_token(token)

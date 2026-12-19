"""
Role-Based Access Control (RBAC) with Policy Engine
"""

from enum import Enum
from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import User, Tenant
from whatsapp_sync.storage.database import get_session
from whatsapp_sync.security.auth import get_current_user


class Permission(str, Enum):
    """System permissions"""
    # Tenant management
    TENANT_CREATE = "tenant:create"
    TENANT_READ = "tenant:read"
    TENANT_UPDATE = "tenant:update"
    TENANT_DELETE = "tenant:delete"
    
    # User management
    USER_CREATE = "user:create"
    USER_READ = "user:read"
    USER_UPDATE = "user:update"
    USER_DELETE = "user:delete"
    USER_LIST = "user:list"
    
    # Contact management
    CONTACT_READ = "contact:read"
    CONTACT_WRITE = "contact:write"
    CONTACT_DELETE = "contact:delete"
    CONTACT_EXPORT = "contact:export"
    
    # Chat management
    CHAT_READ = "chat:read"
    CHAT_WRITE = "chat:write"
    CHAT_DELETE = "chat:delete"
    CHAT_EXPORT = "chat:export"
    
    # Message management
    MESSAGE_READ = "message:read"
    MESSAGE_WRITE = "message:write"
    MESSAGE_DELETE = "message:delete"
    MESSAGE_EXPORT = "message:export"
    MESSAGE_SEARCH = "message:search"
    
    # Media management
    MEDIA_READ = "media:read"
    MEDIA_WRITE = "media:write"
    MEDIA_DELETE = "media:delete"
    
    # Ingestion
    INGESTION_RUN = "ingestion:run"
    INGESTION_READ = "ingestion:read"
    INGESTION_CONFIG = "ingestion:config"
    
    # Subscription
    SUBSCRIPTION_CREATE = "subscription:create"
    SUBSCRIPTION_READ = "subscription:read"
    SUBSCRIPTION_UPDATE = "subscription:update"
    SUBSCRIPTION_DELETE = "subscription:delete"
    
    # Connector
    CONNECTOR_CREATE = "connector:create"
    CONNECTOR_READ = "connector:read"
    CONNECTOR_UPDATE = "connector:update"
    CONNECTOR_DELETE = "connector:delete"
    
    # Admin
    ADMIN_ACCESS = "admin:access"
    AUDIT_READ = "audit:read"
    SETTINGS_READ = "settings:read"
    SETTINGS_WRITE = "settings:write"
    
    # Analytics
    ANALYTICS_READ = "analytics:read"
    ANALYTICS_EXPORT = "analytics:export"


class Role(str, Enum):
    """System roles"""
    SUPER_ADMIN = "super_admin"
    TENANT_ADMIN = "tenant_admin"
    TENANT_MANAGER = "tenant_manager"
    ANALYST = "analyst"
    VIEWER = "viewer"
    INGESTION_OPERATOR = "ingestion_operator"
    API_CLIENT = "api_client"


# Role -> Permissions mapping
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.SUPER_ADMIN: set(Permission),  # All permissions
    
    Role.TENANT_ADMIN: {
        Permission.TENANT_READ,
        Permission.TENANT_UPDATE,
        Permission.USER_CREATE,
        Permission.USER_READ,
        Permission.USER_UPDATE,
        Permission.USER_DELETE,
        Permission.USER_LIST,
        Permission.CONTACT_READ,
        Permission.CONTACT_WRITE,
        Permission.CONTACT_DELETE,
        Permission.CONTACT_EXPORT,
        Permission.CHAT_READ,
        Permission.CHAT_WRITE,
        Permission.CHAT_DELETE,
        Permission.CHAT_EXPORT,
        Permission.MESSAGE_READ,
        Permission.MESSAGE_WRITE,
        Permission.MESSAGE_DELETE,
        Permission.MESSAGE_EXPORT,
        Permission.MESSAGE_SEARCH,
        Permission.MEDIA_READ,
        Permission.MEDIA_WRITE,
        Permission.MEDIA_DELETE,
        Permission.INGESTION_RUN,
        Permission.INGESTION_READ,
        Permission.INGESTION_CONFIG,
        Permission.SUBSCRIPTION_CREATE,
        Permission.SUBSCRIPTION_READ,
        Permission.SUBSCRIPTION_UPDATE,
        Permission.SUBSCRIPTION_DELETE,
        Permission.CONNECTOR_CREATE,
        Permission.CONNECTOR_READ,
        Permission.CONNECTOR_UPDATE,
        Permission.CONNECTOR_DELETE,
        Permission.ADMIN_ACCESS,
        Permission.AUDIT_READ,
        Permission.SETTINGS_READ,
        Permission.SETTINGS_WRITE,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
    },
    
    Role.TENANT_MANAGER: {
        Permission.USER_READ,
        Permission.USER_LIST,
        Permission.CONTACT_READ,
        Permission.CONTACT_WRITE,
        Permission.CHAT_READ,
        Permission.CHAT_WRITE,
        Permission.MESSAGE_READ,
        Permission.MESSAGE_SEARCH,
        Permission.MEDIA_READ,
        Permission.INGESTION_RUN,
        Permission.INGESTION_READ,
        Permission.SUBSCRIPTION_READ,
        Permission.CONNECTOR_READ,
        Permission.SETTINGS_READ,
        Permission.ANALYTICS_READ,
    },
    
    Role.ANALYST: {
        Permission.CONTACT_READ,
        Permission.CHAT_READ,
        Permission.MESSAGE_READ,
        Permission.MESSAGE_SEARCH,
        Permission.MESSAGE_EXPORT,
        Permission.CHAT_EXPORT,
        Permission.CONTACT_EXPORT,
        Permission.MEDIA_READ,
        Permission.ANALYTICS_READ,
        Permission.ANALYTICS_EXPORT,
    },
    
    Role.VIEWER: {
        Permission.CONTACT_READ,
        Permission.CHAT_READ,
        Permission.MESSAGE_READ,
        Permission.MESSAGE_SEARCH,
    },
    
    Role.INGESTION_OPERATOR: {
        Permission.INGESTION_RUN,
        Permission.INGESTION_READ,
        Permission.INGESTION_CONFIG,
        Permission.SUBSCRIPTION_READ,
        Permission.CONNECTOR_READ,
        Permission.CONTACT_READ,
        Permission.CHAT_READ,
    },
    
    Role.API_CLIENT: {
        Permission.CONTACT_READ,
        Permission.CHAT_READ,
        Permission.MESSAGE_READ,
        Permission.MESSAGE_SEARCH,
        Permission.MESSAGE_EXPORT,
        Permission.CHAT_EXPORT,
        Permission.CONTACT_EXPORT,
        Permission.MEDIA_READ,
    },
}


class PolicyEngine:
    """Policy evaluation engine for authorization"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
    
    def get_role_permissions(self, role: Role) -> set[Permission]:
        """Get permissions for a role"""
        return ROLE_PERMISSIONS.get(role, set())
    
    def user_has_permission(self, user: User, permission: Permission, tenant_id: UUID) -> bool:
        """Check if user has permission (with tenant isolation)"""
        # Super admin has all permissions across all tenants
        if user.is_superuser:
            return True
        
        # Check tenant isolation
        if user.tenant_id != tenant_id:
            return False
        
        # Get user's role (from preferences or default)
        role_str = user.preferences.get("role", Role.VIEWER.value)
        try:
            role = Role(role_str)
        except ValueError:
            role = Role.VIEWER
        
        permissions = self.get_role_permissions(role)
        return permission in permissions
    
    def user_has_any_permission(self, user: User, permissions: list[Permission], tenant_id: UUID) -> bool:
        """Check if user has any of the given permissions"""
        return any(self.user_has_permission(user, p, tenant_id) for p in permissions)
    
    def user_has_all_permissions(self, user: User, permissions: list[Permission], tenant_id: UUID) -> bool:
        """Check if user has all of the given permissions"""
        return all(self.user_has_permission(user, p, tenant_id) for p in permissions)
    
    def get_user_permissions(self, user: User, tenant_id: UUID) -> set[Permission]:
        """Get all permissions for a user in a tenant"""
        if user.is_superuser:
            return set(Permission)
        
        if user.tenant_id != tenant_id:
            return set()
        
        role_str = user.preferences.get("role", Role.VIEWER.value)
        try:
            role = Role(role_str)
        except ValueError:
            role = Role.VIEWER
        
        return self.get_role_permissions(role)


# Global instance
_policy_engine: Optional[PolicyEngine] = None


def get_policy_engine() -> PolicyEngine:
    global _policy_engine
    if _policy_engine is None:
        _policy_engine = PolicyEngine()
    return _policy_engine


# =========================================================================
# FastAPI Dependencies for Authorization
# =========================================================================

def require_permission(permission: Permission):
    """Dependency that requires a specific permission"""
    async def _check_permission(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        policy = get_policy_engine()
        tenant_id = getattr(current_user, 'tenant_id', current_user.tenant_id)
        
        if not policy.user_has_permission(current_user, permission, tenant_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {permission.value}",
            )
        return current_user
    
    return _check_permission


def require_any_permission(permissions: list[Permission]):
    """Dependency that requires any of the given permissions"""
    async def _check_permissions(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        policy = get_policy_engine()
        tenant_id = getattr(current_user, 'tenant_id', current_user.tenant_id)
        
        if not policy.user_has_any_permission(current_user, permissions, tenant_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: requires one of {[p.value for p in permissions]}",
            )
        return current_user
    
    return _check_permissions


def require_all_permissions(permissions: list[Permission]):
    """Dependency that requires all of the given permissions"""
    async def _check_permissions(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        policy = get_policy_engine()
        tenant_id = getattr(current_user, 'tenant_id', current_user.tenant_id)
        
        if not policy.user_has_all_permissions(current_user, permissions, tenant_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: requires all of {[p.value for p in permissions]}",
            )
        return current_user
    
    return _check_permissions


def require_role(role: Role):
    """Dependency that requires a specific role"""
    async def _check_role(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        if current_user.is_superuser:
            return current_user
        
        user_role_str = current_user.preferences.get("role", Role.VIEWER.value)
        try:
            user_role = Role(user_role_str)
        except ValueError:
            user_role = Role.VIEWER
        
        # Role hierarchy: super_admin > tenant_admin > tenant_manager > analyst > viewer
        role_hierarchy = {
            Role.SUPER_ADMIN: 5,
            Role.TENANT_ADMIN: 4,
            Role.TENANT_MANAGER: 3,
            Role.ANALYST: 2,
            Role.VIEWER: 1,
            Role.INGESTION_OPERATOR: 2,
            Role.API_CLIENT: 1,
        }
        
        if role_hierarchy.get(user_role, 0) < role_hierarchy.get(role, 0):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role required: {role.value}",
            )
        return current_user
    
    return _check_role


# Convenience dependencies
require_admin = require_role(Role.TENANT_ADMIN)
require_super_admin = require_role(Role.SUPER_ADMIN)
require_analyst = require_role(Role.ANALYST)
require_ingestion_operator = require_role(Role.INGESTION_OPERATOR)

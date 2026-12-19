"""
Audit Logging - Immutable audit trail for compliance
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from whatsapp_sync.config import get_settings
from whatsapp_sync.domain.models import AuditLog, AuditAction, User
from whatsapp_sync.storage.database import get_database_manager


class AuditLogger:
    """Immutable audit logger for compliance"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.db = get_database_manager()
    
    async def log(
        self,
        tenant_id: UUID,
        action: AuditAction,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        api_key_id: Optional[UUID] = None,
        session_id: Optional[UUID] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        old_values: dict = None,
        new_values: dict = None,
        changed_fields: list[str] = None,
        correlation_id: Optional[UUID] = None,
        request_id: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        metadata: dict = None,
    ) -> AuditLog:
        """Create an audit log entry"""
        
        # Calculate changed fields if not provided
        if changed_fields is None and old_values and new_values:
            changed_fields = [
                k for k in set(old_values.keys()) | set(new_values.keys())
                if old_values.get(k) != new_values.get(k)
            ]
        
        audit_log = AuditLog(
            tenant_id=tenant_id,
            user_id=user_id,
            api_key_id=api_key_id,
            session_id=session_id,
            ip_address=ip_address,
            user_agent=user_agent,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            old_values=old_values or {},
            new_values=new_values or {},
            changed_fields=changed_fields or [],
            correlation_id=correlation_id,
            request_id=request_id,
            endpoint=endpoint,
            method=method,
            status_code=status_code,
            metadata=metadata or {},
        )
        
        async with self.db.session() as session:
            session.add(audit_log)
            await session.commit()
            await session.refresh(audit_log)
        
        return audit_log
    
    async def log_create(
        self,
        tenant_id: UUID,
        resource_type: str,
        resource_id: UUID,
        new_values: dict,
        user_id: Optional[UUID] = None,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.CREATE,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            new_values=new_values,
            **kwargs,
        )
    
    async def log_read(
        self,
        tenant_id: UUID,
        resource_type: str,
        resource_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.READ,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            **kwargs,
        )
    
    async def log_update(
        self,
        tenant_id: UUID,
        resource_type: str,
        resource_id: UUID,
        old_values: dict,
        new_values: dict,
        user_id: Optional[UUID] = None,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.UPDATE,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            old_values=old_values,
            new_values=new_values,
            **kwargs,
        )
    
    async def log_delete(
        self,
        tenant_id: UUID,
        resource_type: str,
        resource_id: UUID,
        old_values: dict,
        user_id: Optional[UUID] = None,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.DELETE,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            old_values=old_values,
            **kwargs,
        )
    
    async def log_export(
        self,
        tenant_id: UUID,
        resource_type: str,
        user_id: Optional[UUID] = None,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.EXPORT,
            resource_type=resource_type,
            user_id=user_id,
            **kwargs,
        )
    
    async def log_login(
        self,
        tenant_id: UUID,
        user_id: UUID,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        success: bool = True,
        **kwargs,
    ) -> AuditLog:
        return await self.log(
            tenant_id=tenant_id,
            action=AuditAction.LOGIN,
            resource_type="session",
            resource_id=user_id,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"success": success, **kwargs.get("metadata", {})},
        )
    
    async def get_audit_trail(
        self,
        tenant_id: UUID,
        resource_type: Optional[str] = None,
        resource_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
        action: Optional[AuditAction] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditLog]:
        """Query audit trail"""
        async with self.db.session() as session:
            stmt = select(AuditLog).where(AuditLog.tenant_id == tenant_id)
            
            if resource_type:
                stmt = stmt.where(AuditLog.resource_type == resource_type)
            if resource_id:
                stmt = stmt.where(AuditLog.resource_id == resource_id)
            if user_id:
                stmt = stmt.where(AuditLog.user_id == user_id)
            if action:
                stmt = stmt.where(AuditLog.action == action)
            if date_from:
                stmt = stmt.where(AuditLog.created_at >= date_from)
            if date_to:
                stmt = stmt.where(AuditLog.created_at <= date_to)
            
            stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
            result = await session.execute(stmt)
            return list(result.scalars().all())


# Global instance
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger() -> AuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


# Convenience decorator
def audit_log(
    action: AuditAction,
    resource_type: str,
    get_resource_id=lambda result: result.id if hasattr(result, 'id') else None,
    get_old_values=lambda *args, **kwargs: {},
    get_new_values=lambda result: result.__dict__ if hasattr(result, '__dict__') else {},
):
    """Decorator to automatically audit function calls"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            # This would need integration with request context
            # For now, just call the function
            result = await func(*args, **kwargs)
            return result
        return wrapper
    return decorator

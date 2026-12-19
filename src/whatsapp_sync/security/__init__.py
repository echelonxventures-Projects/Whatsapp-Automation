"""
Security module - Encryption, Authentication, Authorization, Audit
"""

from whatsapp_sync.security.encryption import (
    EncryptionManager,
    get_encryption_manager,
    encrypt_field,
    decrypt_field,
)
from whatsapp_sync.security.auth import (
    AuthManager,
    get_auth_manager,
    create_access_token,
    create_refresh_token,
    verify_token,
    get_current_user,
    get_current_active_user,
)
from whatsapp_sync.security.rbac import (
    Permission,
    Role,
    PolicyEngine,
    get_policy_engine,
    require_permission,
)
from whatsapp_sync.security.audit import (
    AuditLogger,
    get_audit_logger,
    audit_log,
)

__all__ = [
    "EncryptionManager",
    "get_encryption_manager",
    "encrypt_field",
    "decrypt_field",
    "AuthManager",
    "get_auth_manager",
    "create_access_token",
    "create_refresh_token",
    "verify_token",
    "get_current_user",
    "get_current_active_user",
    "Permission",
    "Role",
    "PolicyEngine",
    "get_policy_engine",
    "require_permission",
    "AuditLogger",
    "get_audit_logger",
    "audit_log",
]

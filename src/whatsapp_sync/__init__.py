"""
WhatsApp Automation Platform
Production-grade, multi-tenant WhatsApp data platform
"""

__version__ = "0.1.0"
__author__ = "Bipin"
__email__ = "bipin@echelonxventures.com"

# Main exports
from whatsapp_sync.config import Settings, get_settings
from whatsapp_sync.domain.models import (
    Tenant,
    User,
    Contact,
    Chat,
    Message,
    Media,
    Subscription,
    Connector,
    IngestionJob,
    AuditLog,
)

__all__ = [
    "__version__",
    "__author__",
    "__email__",
    "Settings",
    "get_settings",
    "Tenant",
    "User",
    "Contact",
    "Chat",
    "Message",
    "Media",
    "Subscription",
    "Connector",
    "IngestionJob",
    "AuditLog",
]

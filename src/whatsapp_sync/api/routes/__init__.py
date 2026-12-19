"""
API Routes module - aggregates all route modules into a single router
"""

from fastapi import APIRouter

from whatsapp_sync.api.routes import (
    auth,
    users,
    contacts,
    chats,
    messages,
    media,
    ingestion,
    search,
    stats,
    audit,
    health,
)

# Create main router and include all sub-routers
router = APIRouter()

router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
router.include_router(users.router, prefix="/users", tags=["Users"])
router.include_router(contacts.router, prefix="/contacts", tags=["Contacts"])
router.include_router(chats.router, prefix="/chats", tags=["Chats"])
router.include_router(messages.router, prefix="/messages", tags=["Messages"])
router.include_router(media.router, prefix="/media", tags=["Media"])
router.include_router(ingestion.router, prefix="/ingestion", tags=["Ingestion"])
router.include_router(search.router, prefix="/search", tags=["Search"])
router.include_router(stats.router, prefix="/stats", tags=["Statistics"])
router.include_router(audit.router, prefix="/audit", tags=["Audit"])
router.include_router(health.router, prefix="/health", tags=["Health"])

__all__ = ["router"]

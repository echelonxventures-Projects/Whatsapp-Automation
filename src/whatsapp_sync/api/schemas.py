"""
Pydantic schemas for API requests/responses
"""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID
from pydantic import BaseModel, Field, EmailStr, ConfigDict


class BaseSchema(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        json_schema_extra={"example": {}},
    )


# =========================================================================
# Common Schemas
# =========================================================================

class PaginationParams(BaseSchema):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class PaginatedResponse(BaseSchema):
    items: list[Any]
    total: int
    limit: int
    offset: int
    has_more: bool


class ErrorResponse(BaseSchema):
    detail: str
    code: Optional[str] = None
    correlation_id: Optional[str] = None


# =========================================================================
# Tenant Schemas
# =========================================================================

class TenantCreate(BaseSchema):
    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=100, pattern="^[a-z0-9-]+$")
    domain: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None


class TenantUpdate(BaseSchema):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    domain: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class TenantResponse(BaseSchema):
    id: UUID
    name: str
    slug: str
    domain: Optional[str]
    description: Optional[str]
    is_active: bool
    settings: dict
    created_at: datetime
    updated_at: datetime


# =========================================================================
# User Schemas
# =========================================================================

class UserCreate(BaseSchema):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=100)
    password: str = Field(..., min_length=8)
    full_name: Optional[str] = Field(None, max_length=255)


class UserUpdate(BaseSchema):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = None
    is_verified: Optional[bool] = None
    preferences: Optional[dict] = None
    timezone: Optional[str] = None
    locale: Optional[str] = None


class UserResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    email: str
    username: str
    full_name: Optional[str]
    is_active: bool
    is_superuser: bool
    is_verified: bool
    last_login_at: Optional[datetime]
    preferences: dict
    timezone: str
    locale: str
    created_at: datetime
    updated_at: datetime


class UserWithToken(UserResponse):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# =========================================================================
# Auth Schemas
# =========================================================================

class LoginRequest(BaseSchema):
    email: EmailStr
    password: str
    tenant_id: Optional[UUID] = None


class TokenRefreshRequest(BaseSchema):
    refresh_token: str


class TokenResponse(BaseSchema):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class APIKeyCreate(BaseSchema):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[str] = Field(default_factory=list)
    expires_in_days: Optional[int] = Field(None, ge=1, le=365)


class APIKeyResponse(BaseSchema):
    id: UUID
    name: str
    key_prefix: str
    scopes: list[str]
    expires_at: Optional[datetime]
    last_used_at: Optional[datetime]
    created_at: datetime


class APIKeyWithSecret(APIKeyResponse):
    key: str  # Only returned on creation


# =========================================================================
# Contact Schemas
# =========================================================================

class ContactResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    wa_id: str
    phone_normalized: Optional[str]
    phone_raw: Optional[str]
    name: Optional[str]
    push_name: Optional[str]
    contact_type: str
    is_blocked: bool
    is_spam: bool
    is_business: bool
    profile_pic_url: Optional[str]
    about: Optional[str]
    source: str
    created_at: datetime
    updated_at: datetime


class ContactSearchParams(PaginationParams):
    q: Optional[str] = None
    contact_type: Optional[str] = None
    is_blocked: Optional[bool] = None
    is_business: Optional[bool] = None


# =========================================================================
# Chat Schemas
# =========================================================================

class ChatResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    wa_id: str
    name: Optional[str]
    chat_type: str
    description: Optional[str]
    profile_pic_url: Optional[str]
    is_archived: bool
    is_pinned: bool
    mute_until: Optional[datetime]
    last_message_at: Optional[datetime]
    message_count: int
    unread_count: int
    source: str
    created_at: datetime
    updated_at: datetime


class ChatSearchParams(PaginationParams):
    q: Optional[str] = None
    chat_type: Optional[str] = None
    is_archived: Optional[bool] = None
    is_pinned: Optional[bool] = None


class ChatWithParticipants(ChatResponse):
    participants: list[ContactResponse]


# =========================================================================
# Message Schemas
# =========================================================================

class MessageResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    chat_id: UUID
    sender_id: Optional[UUID]
    wa_message_id: str
    wa_chat_id: str
    wa_sender_id: Optional[str]
    text: Optional[str]
    message_type: str
    direction: str
    timestamp: datetime
    structured_content: dict
    reactions: list
    is_from_me: bool
    is_forwarded: bool
    is_starred: bool
    is_system: bool
    reply_to_message_id: Optional[UUID]
    media_id: Optional[UUID]
    synced_at: Optional[datetime]
    created_at: datetime


class MessageSearchParams(PaginationParams):
    q: Optional[str] = None
    chat_id: Optional[UUID] = None
    sender_id: Optional[UUID] = None
    message_type: Optional[str] = None
    direction: Optional[str] = None
    is_from_me: Optional[bool] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    sort: str = "timestamp:desc"


class MessageWithDetails(MessageResponse):
    chat: Optional[ChatResponse] = None
    sender: Optional[ContactResponse] = None
    media: Optional["MediaResponse"] = None


# =========================================================================
# Media Schemas
# =========================================================================

class MediaResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    wa_media_id: Optional[str]
    filename: Optional[str]
    mime_type: str
    media_type: str
    file_size: int
    sha256_hash: str
    width: Optional[int]
    height: Optional[int]
    duration: Optional[float]
    storage_path: str
    storage_bucket: str
    is_encrypted: bool
    download_url: Optional[str]
    created_at: datetime


class MediaUploadResponse(BaseSchema):
    media: MediaResponse
    upload_url: Optional[str] = None


# =========================================================================
# Ingestion Schemas
# =========================================================================

class ConnectorResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    name: str
    connector_type: str
    version: str
    description: Optional[str]
    capabilities: list[str]
    auth_type: str
    is_active: bool
    is_builtin: bool
    is_healthy: bool
    last_health_check: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class SubscriptionCreate(BaseSchema):
    connector_id: UUID
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    config: dict = Field(default_factory=dict)
    selection_policy: dict = Field(default_factory=dict)
    filters: dict = Field(default_factory=dict)
    schedule_cron: Optional[str] = None
    schedule_timezone: str = "UTC"


class SubscriptionUpdate(BaseSchema):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    config: Optional[dict] = None
    selection_policy: Optional[dict] = None
    filters: Optional[dict] = None
    schedule_cron: Optional[str] = None
    status: Optional[str] = None


class SubscriptionResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    connector_id: UUID
    name: str
    description: Optional[str]
    config: dict
    selection_policy: dict
    filters: dict
    schedule_cron: Optional[str]
    schedule_timezone: str
    next_run_at: Optional[datetime]
    last_run_at: Optional[datetime]
    status: str
    error_message: Optional[str]
    total_runs: int
    successful_runs: int
    failed_runs: int
    total_messages_ingested: int
    created_at: datetime
    updated_at: datetime


class IngestionJobResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    subscription_id: Optional[UUID]
    connector_id: UUID
    triggered_by: str
    status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    total_items: int
    processed_items: int
    successful_items: int
    failed_items: int
    new_contacts: int
    new_chats: int
    new_messages: int
    new_media: int
    updated_items: int
    error_message: Optional[str]
    created_at: datetime


# =========================================================================
# Search Schemas
# =========================================================================

class SearchRequest(BaseSchema):
    q: str = Field(..., min_length=1)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    filters: dict = Field(default_factory=dict)


class SearchResult(BaseSchema):
    id: UUID
    type: str  # message, chat, contact
    title: str
    snippet: str
    timestamp: Optional[datetime]
    metadata: dict


# =========================================================================
# Audit Schemas
# =========================================================================

class AuditLogResponse(BaseSchema):
    id: UUID
    tenant_id: UUID
    user_id: Optional[UUID]
    action: str
    resource_type: str
    resource_id: Optional[UUID]
    old_values: dict
    new_values: dict
    changed_fields: list[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    endpoint: Optional[str]
    method: Optional[str]
    status_code: Optional[int]
    created_at: datetime


# =========================================================================
# Stats Schemas
# =========================================================================

class StatsResponse(BaseSchema):
    tenant_id: UUID
    contacts: int
    chats: int
    messages: int
    media: int
    storage_bytes: int
    last_sync: Optional[datetime]

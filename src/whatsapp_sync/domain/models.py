"""
SQLAlchemy 2.0 Domain Models for WhatsApp Automation Platform

This module defines all 22 entities from the P21-inspired data model:
- Tenant, User (multi-tenancy)
- Contact, Chat, Message, Media (core messaging)
- Subscription, Connector, IngestionJob (ingestion pipeline)
- AuditLog (compliance)
"""

import enum
import uuid
from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING

from sqlalchemy import (
    String,
    Text,
    Integer,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    UniqueConstraint,
    CheckConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
    declared_attr,
)
from sqlalchemy.sql import expression

if TYPE_CHECKING:
    from whatsapp_sync.domain.models import (
        Tenant, User, Contact, Chat, Message, Media,
        Subscription, Connector, IngestionJob, AuditLog
    )


class Base(DeclarativeBase):
    """Base class for all models with common configuration"""
    
    type_annotation_map = {
        dict: JSONB,
        list: JSONB,
    }
    
    @declared_attr.directive
    def __tablename__(cls) -> str:
        return cls.__name__.lower()
    
    @declared_attr.directive
    def __table_args__(cls) -> tuple:
        return (
            {"schema": "whatsapp"},
        )


# =============================================================================
# Enums
# =============================================================================

class ContactType(str, enum.Enum):
    INDIVIDUAL = "individual"
    GROUP = "group"
    BROADCAST = "broadcast"
    BUSINESS = "business"
    UNKNOWN = "unknown"


class MessageType(str, enum.Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    DOCUMENT = "document"
    STICKER = "sticker"
    LOCATION = "location"
    CONTACT = "contact"
    POLL = "poll"
    REACTION = "reaction"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class MessageDirection(str, enum.Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"
    SYSTEM = "system"


class IngestionStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"


class ConnectorType(str, enum.Enum):
    WHATSAPP_EXPORT = "whatsapp_export"
    WHATSAPP_BUSINESS_API = "whatsapp_business_api"
    TELEGRAM = "telegram"
    SIGNAL = "signal"
    EMAIL = "email"
    MANUAL = "manual"


class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    ERROR = "error"


class AuditAction(str, enum.Enum):
    CREATE = "create"
    READ = "read"
    UPDATE = "update"
    DELETE = "delete"
    EXPORT = "export"
    IMPORT = "import"
    LOGIN = "login"
    LOGOUT = "logout"
    PERMISSION_CHANGE = "permission_change"


# =============================================================================
# Mixins
# =============================================================================

class TimestampMixin:
    """Mixin for created_at/updated_at timestamps"""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        server_onupdate=func.now(),
        nullable=False,
    )


class UUIDMixin:
    """Mixin for UUID primary key"""
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class SoftDeleteMixin:
    """Mixin for soft delete pattern"""
    deleted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
        index=True,
    )


class TenantMixin:
    """Mixin for multi-tenant isolation"""
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    @declared_attr.directive
    def tenant(cls) -> Mapped["Tenant"]:
        return relationship("Tenant", lazy="selectin")


# =============================================================================
# Core Models
# =============================================================================

class Tenant(UUIDMixin, TimestampMixin, Base):
    """Tenant/Organization - top-level multi-tenancy boundary"""
    
    __tablename__ = "tenant"
    __table_args__ = (
        Index("ix_tenant_slug", "slug", unique=True),
        Index("ix_tenant_domain", "domain", unique=True),
        {"schema": "whatsapp"},
    )
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    settings: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    users: Mapped[List["User"]] = relationship("User", back_populates="tenant", lazy="selectin")
    contacts: Mapped[List["Contact"]] = relationship("Contact", back_populates="tenant", lazy="selectin")
    chats: Mapped[List["Chat"]] = relationship("Chat", back_populates="tenant", lazy="selectin")
    subscriptions: Mapped[List["Subscription"]] = relationship("Subscription", back_populates="tenant", lazy="selectin")
    connectors: Mapped[List["Connector"]] = relationship("Connector", back_populates="tenant", lazy="selectin")
    ingestion_jobs: Mapped[List["IngestionJob"]] = relationship("IngestionJob", back_populates="tenant", lazy="selectin")
    audit_logs: Mapped[List["AuditLog"]] = relationship("AuditLog", back_populates="tenant", lazy="selectin")


class User(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """User account within a tenant"""
    
    __tablename__ = "user"
    __table_args__ = (
        Index("ix_user_tenant_email", "tenant_id", "email", unique=True),
        Index("ix_user_tenant_username", "tenant_id", "username", unique=True),
        Index("ix_user_auth_provider", "tenant_id", "auth_provider", "auth_provider_id"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # OAuth2/OIDC
    auth_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # oidc, google, github, etc.
    auth_provider_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Settings
    preferences: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="users", lazy="selectin")
    api_keys: Mapped[List["APIKey"]] = relationship("APIKey", back_populates="user", lazy="selectin")
    sessions: Mapped[List["Session"]] = relationship("Session", back_populates="user", lazy="selectin")


class APIKey(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """API Keys for programmatic access"""
    
    __tablename__ = "api_key"
    __table_args__ = (
        Index("ix_api_key_tenant_prefix", "tenant_id", "key_prefix"),
        Index("ix_api_key_hash", "key_hash", unique=True),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False)  # First 8 chars for identification
    key_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    scopes: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="api_keys", lazy="selectin")


class Session(UUIDMixin, TimestampMixin, Base):
    """User sessions for JWT refresh tokens"""
    
    __tablename__ = "session"
    __table_args__ = (
        Index("ix_session_user", "user_id"),
        Index("ix_session_token", "token_hash", unique=True),
        Index("ix_session_expires", "expires_at"),
        {"schema": "whatsapp"},
    )
    
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="sessions", lazy="selectin")


# =============================================================================
# Messaging Models
# =============================================================================

class Contact(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Contact/Phone number entity"""
    
    __tablename__ = "contact"
    __table_args__ = (
        Index("ix_contact_tenant_wa_id", "tenant_id", "wa_id", unique=True),
        Index("ix_contact_tenant_phone", "tenant_id", "phone_normalized"),
        Index("ix_contact_name", "tenant_id", "name"),
        CheckConstraint("phone_normalized ~ '^[0-9+]+$'", name="ck_contact_phone_format"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # WhatsApp identifiers
    wa_id: Mapped[str] = mapped_column(String(100), nullable=False)  # phone@c.us or group@g.us
    phone_normalized: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # E.164 format
    phone_raw: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Profile
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    push_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    short_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    verified_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Type & Status
    contact_type: Mapped[ContactType] = mapped_column(
        Enum(ContactType, native_enum=False),
        default=ContactType.UNKNOWN,
        nullable=False,
    )
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_spam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_business: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    # Metadata
    profile_pic_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    about: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), default="whatsapp_export", nullable=False)
    source_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="contacts", lazy="selectin")
    chats_as_participant: Mapped[List["ChatParticipant"]] = relationship(
        "ChatParticipant", back_populates="contact", lazy="selectin"
    )
    sent_messages: Mapped[List["Message"]] = relationship(
        "Message", foreign_keys="Message.sender_id", back_populates="sender", lazy="selectin"
    )


class Chat(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Chat/Conversation entity"""
    
    __tablename__ = "chat"
    __table_args__ = (
        Index("ix_chat_tenant_wa_id", "tenant_id", "wa_id", unique=True),
        Index("ix_chat_tenant_type", "tenant_id", "chat_type"),
        Index("ix_chat_last_message", "tenant_id", "last_message_at"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # WhatsApp identifier
    wa_id: Mapped[str] = mapped_column(String(100), nullable=False)  # phone@c.us or group@g.us
    
    # Chat info
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    chat_type: Mapped[ContactType] = mapped_column(
        Enum(ContactType, native_enum=False),
        default=ContactType.INDIVIDUAL,
        nullable=False,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Media
    profile_pic_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    
    # Settings
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mute_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Activity
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    message_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    
    # Metadata
    source: Mapped[str] = mapped_column(String(50), default="whatsapp_export", nullable=False)
    source_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="chats", lazy="selectin")
    participants: Mapped[List["ChatParticipant"]] = relationship(
        "ChatParticipant", back_populates="chat", lazy="selectin", cascade="all, delete-orphan"
    )
    messages: Mapped[List["Message"]] = relationship(
        "Message", back_populates="chat", lazy="selectin", order_by="Message.timestamp.desc()"
    )


class ChatParticipant(UUIDMixin, TimestampMixin, Base):
    """Many-to-many relationship between Chat and Contact"""
    
    __tablename__ = "chat_participant"
    __table_args__ = (
        Index("ix_chat_participant_chat", "chat_id"),
        Index("ix_chat_participant_contact", "contact_id"),
        UniqueConstraint("chat_id", "contact_id", name="uq_chat_participant"),
        {"schema": "whatsapp"},
    )
    
    chat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.chat.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.contact.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Role in chat
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_creator: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    left_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Relationships
    chat: Mapped["Chat"] = relationship("Chat", back_populates="participants", lazy="selectin")
    contact: Mapped["Contact"] = relationship("Contact", back_populates="chats_as_participant", lazy="selectin")


class Message(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Message entity - core of the platform"""
    
    __tablename__ = "message"
    __table_args__ = (
        Index("ix_message_tenant_chat_time", "tenant_id", "chat_id", "timestamp"),
        Index("ix_message_tenant_sender_time", "tenant_id", "sender_id", "timestamp"),
        Index("ix_message_tenant_type", "tenant_id", "message_type"),
        Index("ix_message_tenant_direction", "tenant_id", "direction"),
        Index("ix_message_tenant_synced", "tenant_id", "synced_at"),
        Index("ix_message_wa_id", "tenant_id", "wa_message_id", unique=True),
        Index("ix_message_search", "tenant_id", "text", postgresql_using="gin"),
        CheckConstraint("timestamp IS NOT NULL", name="ck_message_timestamp_required"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Chat & Sender
    chat_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.chat.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.contact.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    
    # WhatsApp identifiers
    wa_message_id: Mapped[str] = mapped_column(String(100), nullable=False)
    wa_chat_id: Mapped[str] = mapped_column(String(100), nullable=False)
    wa_sender_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Content
    text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    message_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, native_enum=False),
        default=MessageType.TEXT,
        nullable=False,
    )
    direction: Mapped[MessageDirection] = mapped_column(
        Enum(MessageDirection, native_enum=False),
        default=MessageDirection.INBOUND,
        nullable=False,
    )
    
    # Media
    media_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.media.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    thumbnail_media_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.media.id", ondelete="SET NULL"),
        nullable=True,
    )
    
    # Structured content (for polls, locations, contacts, reactions)
    structured_content: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Timestamps
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    edited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Status
    is_from_me: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_forwarded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_starred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    # Reply/Quote
    reply_to_message_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.message.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    
    # Reactions (stored as array of reaction objects)
    reactions: Mapped[List[dict]] = mapped_column(JSONB, default=list, nullable=False)
    
    # Sync status
    synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    sync_source: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    # Search
    search_vector: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # For FTS
    
    # Metadata
    source: Mapped[str] = mapped_column(String(50), default="whatsapp_export", nullable=False)
    source_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="messages", lazy="selectin")
    chat: Mapped["Chat"] = relationship("Chat", back_populates="messages", lazy="selectin")
    sender: Mapped[Optional["Contact"]] = relationship(
        "Contact", foreign_keys=[sender_id], back_populates="sent_messages", lazy="selectin"
    )
    media: Mapped[Optional["Media"]] = relationship(
        "Media", foreign_keys=[media_id], lazy="selectin"
    )
    thumbnail: Mapped[Optional["Media"]] = relationship(
        "Media", foreign_keys=[thumbnail_media_id], lazy="selectin"
    )
    reply_to: Mapped[Optional["Message"]] = relationship(
        "Message", remote_side="Message.id", lazy="selectin"
    )


class Media(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Media files (images, videos, documents, audio)"""
    
    __tablename__ = "media"
    __table_args__ = (
        Index("ix_media_tenant_type", "tenant_id", "media_type"),
        Index("ix_media_tenant_hash", "tenant_id", "sha256_hash"),
        Index("ix_media_wa_id", "tenant_id", "wa_media_id", unique=True),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # WhatsApp identifier
    wa_media_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # File info
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    media_type: Mapped[MessageType] = mapped_column(
        Enum(MessageType, native_enum=False),
        nullable=False,
    )
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    
    # Dimensions (for images/videos)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration: Mapped[Optional[float]] = mapped_column(nullable=True)  # seconds for audio/video
    
    # Storage
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_bucket: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(50), default="s3", nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    encryption_key_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Access
    download_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    download_url_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Processing
    is_processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="media", lazy="selectin")
    messages: Mapped[List["Message"]] = relationship(
        "Message", foreign_keys="Message.media_id", back_populates="media", lazy="selectin"
    )
    thumbnails: Mapped[List["Message"]] = relationship(
        "Message", foreign_keys="Message.thumbnail_media_id", back_populates="thumbnail", lazy="selectin"
    )


# =============================================================================
# Ingestion Pipeline Models
# =============================================================================

class Subscription(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Subscription to a data source"""
    
    __tablename__ = "subscription"
    __table_args__ = (
        Index("ix_subscription_tenant_connector", "tenant_id", "connector_id"),
        Index("ix_subscription_tenant_status", "tenant_id", "status"),
        Index("ix_subscription_next_run", "next_run_at"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    connector_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.connector.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Configuration
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Selection policy (P21-inspired)
    selection_policy: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    filters: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Scheduling
    schedule_cron: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    schedule_timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Status
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, native_enum=False),
        default=SubscriptionStatus.ACTIVE,
        nullable=False,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_consecutive_failures: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    
    # Stats
    total_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_messages_ingested: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="subscriptions", lazy="selectin")
    connector: Mapped["Connector"] = relationship("Connector", back_populates="subscriptions", lazy="selectin")
    ingestion_jobs: Mapped[List["IngestionJob"]] = relationship("IngestionJob", back_populates="subscription", lazy="selectin")


class Connector(UUIDMixin, TimestampMixin, SoftDeleteMixin, TenantMixin, Base):
    """Data source connector definition"""
    
    __tablename__ = "connector"
    __table_args__ = (
        Index("ix_connector_tenant_type", "tenant_id", "connector_type"),
        Index("ix_connector_tenant_name", "tenant_id", "name"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    connector_type: Mapped[ConnectorType] = mapped_column(
        Enum(ConnectorType, native_enum=False),
        nullable=False,
    )
    version: Mapped[str] = mapped_column(String(50), default="1.0.0", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Capabilities (P21-inspired 14 capabilities)
    capabilities: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    
    # Configuration schema (JSON Schema)
    config_schema: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    default_config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Authentication
    auth_type: Mapped[str] = mapped_column(String(50), default="none", nullable=False)
    auth_config: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Health
    health_check_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    last_health_check: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_healthy: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    # Status
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="connectors", lazy="selectin")
    subscriptions: Mapped[List["Subscription"]] = relationship("Subscription", back_populates="connector", lazy="selectin")
    ingestion_jobs: Mapped[List["IngestionJob"]] = relationship("IngestionJob", back_populates="connector", lazy="selectin")


class IngestionJob(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Individual ingestion execution"""
    
    __tablename__ = "ingestion_job"
    __table_args__ = (
        Index("ix_ingestion_job_tenant_subscription", "tenant_id", "subscription_id"),
        Index("ix_ingestion_job_tenant_connector", "tenant_id", "connector_id"),
        Index("ix_ingestion_job_status", "tenant_id", "status"),
        Index("ix_ingestion_job_started", "started_at"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.subscription.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    connector_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.connector.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Trigger
    triggered_by: Mapped[str] = mapped_column(String(50), default="schedule", nullable=False)  # schedule, manual, webhook
    trigger_ref: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Execution
    status: Mapped[IngestionStatus] = mapped_column(
        Enum(IngestionStatus, native_enum=False),
        default=IngestionStatus.PENDING,
        nullable=False,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Progress
    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    processed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    
    # Results
    new_contacts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    new_chats: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    new_messages: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    new_media: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    
    # Errors
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_details: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Metadata
    config_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    worker_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="ingestion_jobs", lazy="selectin")
    subscription: Mapped[Optional["Subscription"]] = relationship("Subscription", back_populates="ingestion_jobs", lazy="selectin")
    connector: Mapped["Connector"] = relationship("Connector", back_populates="ingestion_jobs", lazy="selectin")


# =============================================================================
# Audit & Compliance
# =============================================================================

class AuditLog(UUIDMixin, TimestampMixin, TenantMixin, Base):
    """Immutable audit log for compliance"""
    
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_tenant_time", "tenant_id", "created_at"),
        Index("ix_audit_log_tenant_user", "tenant_id", "user_id"),
        Index("ix_audit_log_tenant_action", "tenant_id", "action"),
        Index("ix_audit_log_tenant_resource", "tenant_id", "resource_type", "resource_id"),
        Index("ix_audit_log_correlation", "correlation_id"),
        CheckConstraint("created_at IS NOT NULL", name="ck_audit_log_created_at"),
        {"schema": "whatsapp"},
    )
    
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.tenant.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    
    # Actor
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.user.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    api_key_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.api_key.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("whatsapp.session.id", ondelete="SET NULL"),
        nullable=True,
    )
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Action
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction, native_enum=False),
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    
    # Changes
    old_values: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    new_values: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    changed_fields: Mapped[List[str]] = mapped_column(JSONB, default=list, nullable=False)
    
    # Context
    correlation_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    endpoint: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    method: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Metadata
    metadata: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    
    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="audit_logs", lazy="selectin")

"""
Initial Schema Migration for WhatsApp Automation Platform

Creates all 22 tables in the whatsapp schema with proper indexes,
foreign keys, check constraints, and UUID generation.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20240101_000000"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "whatsapp"


def upgrade() -> None:
    # Create schema
    op.execute(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")

    # Enable required extensions
    for ext in ["pgcrypto", "pg_trgm", "btree_gin", "btree_gist", "uuid-ossp"]:
        op.execute(f'CREATE EXTENSION IF NOT EXISTS "{ext}"')

    # =============================================================================
    # Core Tables
    # =============================================================================

    # Tenant table
    op.create_table(
        "tenant",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False, unique=True),
        sa.Column("domain", sa.String(255), nullable=True, unique=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("settings", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("trial_ends_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_index("ix_tenant_slug", "tenant", ["slug"], unique=True, schema=SCHEMA)
    op.create_index("ix_tenant_domain", "tenant", ["domain"], unique=True, schema=SCHEMA)

    # User table
    op.create_table(
        "user",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(100), nullable=False),
        sa.Column("full_name", sa.String(255), nullable=True),
        sa.Column("password_hash", sa.String(255), nullable=True),
        sa.Column("auth_provider", sa.String(50), nullable=True),
        sa.Column("auth_provider_id", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("is_superuser", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_verified", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("preferences", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("timezone", sa.String(50), nullable=False, server_default=sa.text("'UTC'")),
        sa.Column("locale", sa.String(10), nullable=False, server_default=sa.text("'en'")),
        schema=SCHEMA,
    )
    op.create_index("ix_user_tenant_email", "user", ["tenant_id", "email"], unique=True, schema=SCHEMA)
    op.create_index("ix_user_tenant_username", "user", ["tenant_id", "username"], unique=True, schema=SCHEMA)
    op.create_index("ix_user_auth_provider", "user", ["tenant_id", "auth_provider", "auth_provider_id"], schema=SCHEMA)
    op.create_index("ix_user_deleted_at", "user", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_user_is_deleted", "user", ["is_deleted"], schema=SCHEMA)

    # APIKey table
    op.create_table(
        "api_key",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.user.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("key_prefix", sa.String(20), nullable=False),
        sa.Column("key_hash", sa.String(255), nullable=False, unique=True),
        sa.Column("scopes", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_index("ix_api_key_tenant_prefix", "api_key", ["tenant_id", "key_prefix"], schema=SCHEMA)
    op.create_index("ix_api_key_hash", "api_key", ["key_hash"], unique=True, schema=SCHEMA)
    op.create_index("ix_api_key_deleted_at", "api_key", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_api_key_is_deleted", "api_key", ["is_deleted"], schema=SCHEMA)

    # Session table
    op.create_table(
        "session",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.user.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("token_hash", sa.String(255), nullable=False, unique=True),
        sa.Column("refresh_token_hash", sa.String(255), nullable=False, unique=True),
        sa.Column("user_agent", sa.Text, nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_index("ix_session_user", "session", ["user_id"], schema=SCHEMA)
    op.create_index("ix_session_token", "session", ["token_hash"], unique=True, schema=SCHEMA)
    op.create_index("ix_session_expires", "session", ["expires_at"], schema=SCHEMA)

    # =============================================================================
    # Messaging Tables
    # =============================================================================

    # Contact table
    op.create_table(
        "contact",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("wa_id", sa.String(100), nullable=False),
        sa.Column("phone_normalized", sa.String(20), nullable=True),
        sa.Column("phone_raw", sa.String(50), nullable=True),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("push_name", sa.String(255), nullable=True),
        sa.Column("short_name", sa.String(100), nullable=True),
        sa.Column("verified_name", sa.String(255), nullable=True),
        sa.Column("contact_type", sa.String(20), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("is_blocked", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_spam", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_business", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("profile_pic_url", sa.String(500), nullable=True),
        sa.Column("about", sa.Text, nullable=True),
        sa.Column("source", sa.String(50), nullable=False, server_default=sa.text("'whatsapp_export'")),
        sa.Column("source_data", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_index("ix_contact_tenant_wa_id", "contact", ["tenant_id", "wa_id"], unique=True, schema=SCHEMA)
    op.create_index("ix_contact_tenant_phone", "contact", ["tenant_id", "phone_normalized"], schema=SCHEMA)
    op.create_index("ix_contact_name", "contact", ["tenant_id", "name"], schema=SCHEMA)
    op.create_index("ix_contact_deleted_at", "contact", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_contact_is_deleted", "contact", ["is_deleted"], schema=SCHEMA)
    op.create_check_constraint(
        "ck_contact_phone_format",
        "contact",
        "phone_normalized ~ '^[0-9+]+$'",
        schema=SCHEMA,
    )

    # Chat table
    op.create_table(
        "chat",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("wa_id", sa.String(100), nullable=False),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("chat_type", sa.String(20), nullable=False, server_default=sa.text("'individual'")),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("profile_pic_url", sa.String(500), nullable=True),
        sa.Column("is_archived", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_pinned", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("mute_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("message_count", sa.BigInteger, nullable=False, server_default=sa.text("0")),
        sa.Column("unread_count", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("source", sa.String(50), nullable=False, server_default=sa.text("'whatsapp_export'")),
        sa.Column("source_data", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_index("ix_chat_tenant_wa_id", "chat", ["tenant_id", "wa_id"], unique=True, schema=SCHEMA)
    op.create_index("ix_chat_tenant_type", "chat", ["tenant_id", "chat_type"], schema=SCHEMA)
    op.create_index("ix_chat_last_message", "chat", ["tenant_id", "last_message_at"], schema=SCHEMA)
    op.create_index("ix_chat_deleted_at", "chat", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_chat_is_deleted", "chat", ["is_deleted"], schema=SCHEMA)

    # ChatParticipant table
    op.create_table(
        "chat_participant",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("chat_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.chat.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("contact_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.contact.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("is_admin", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_creator", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        schema=SCHEMA,
    )
    op.create_index("ix_chat_participant_chat", "chat_participant", ["chat_id"], schema=SCHEMA)
    op.create_index("ix_chat_participant_contact", "chat_participant", ["contact_id"], schema=SCHEMA)
    op.create_unique_constraint("uq_chat_participant", "chat_participant", ["chat_id", "contact_id"], schema=SCHEMA)

    # Message table
    op.create_table(
        "message",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("chat_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.chat.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.contact.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("wa_message_id", sa.String(100), nullable=False),
        sa.Column("wa_chat_id", sa.String(100), nullable=False),
        sa.Column("wa_sender_id", sa.String(100), nullable=True),
        sa.Column("text", sa.Text, nullable=True),
        sa.Column("message_type", sa.String(20), nullable=False, server_default=sa.text("'text'")),
        sa.Column("direction", sa.String(20), nullable=False, server_default=sa.text("'inbound'")),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.media.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("thumbnail_media_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.media.id", ondelete="SET NULL"), nullable=True),
        sa.Column("structured_content", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_from_me", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_forwarded", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_starred", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("is_system", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("reply_to_message_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.message.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("reactions", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("sync_source", sa.String(50), nullable=True),
        sa.Column("search_vector", sa.Text, nullable=True),
        sa.Column("source", sa.String(50), nullable=False, server_default=sa.text("'whatsapp_export'")),
        sa.Column("source_data", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_index("ix_message_tenant_chat_time", "message", ["tenant_id", "chat_id", "timestamp"], schema=SCHEMA)
    op.create_index("ix_message_tenant_sender_time", "message", ["tenant_id", "sender_id", "timestamp"], schema=SCHEMA)
    op.create_index("ix_message_tenant_type", "message", ["tenant_id", "message_type"], schema=SCHEMA)
    op.create_index("ix_message_tenant_direction", "message", ["tenant_id", "direction"], schema=SCHEMA)
    op.create_index("ix_message_tenant_synced", "message", ["tenant_id", "synced_at"], schema=SCHEMA)
    op.create_index("ix_message_wa_id", "message", ["tenant_id", "wa_message_id"], unique=True, schema=SCHEMA)
    op.create_index("ix_message_search", "message", ["tenant_id", "text"], postgresql_using="gin", schema=SCHEMA)
    op.create_index("ix_message_deleted_at", "message", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_message_is_deleted", "message", ["is_deleted"], schema=SCHEMA)
    op.create_check_constraint(
        "ck_message_timestamp_required",
        "message",
        "timestamp IS NOT NULL",
        schema=SCHEMA,
    )

    # Media table
    op.create_table(
        "media",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("wa_media_id", sa.String(100), nullable=True),
        sa.Column("filename", sa.String(255), nullable=True),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("media_type", sa.String(20), nullable=False),
        sa.Column("file_size", sa.BigInteger, nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("width", sa.Integer, nullable=True),
        sa.Column("height", sa.Integer, nullable=True),
        sa.Column("duration", sa.Float, nullable=True),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("storage_bucket", sa.String(100), nullable=False),
        sa.Column("storage_provider", sa.String(50), nullable=False, server_default=sa.text("'s3'")),
        sa.Column("is_encrypted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("encryption_key_id", sa.String(100), nullable=True),
        sa.Column("download_url", sa.String(500), nullable=True),
        sa.Column("download_url_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_processed", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("processing_error", sa.Text, nullable=True),
        sa.Column("metadata", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_index("ix_media_tenant_type", "media", ["tenant_id", "media_type"], schema=SCHEMA)
    op.create_index("ix_media_tenant_hash", "media", ["tenant_id", "sha256_hash"], schema=SCHEMA)
    op.create_index("ix_media_wa_id", "media", ["tenant_id", "wa_media_id"], unique=True, schema=SCHEMA)
    op.create_index("ix_media_deleted_at", "media", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_media_is_deleted", "media", ["is_deleted"], schema=SCHEMA)

    # =============================================================================
    # Ingestion Pipeline Tables
    # =============================================================================

    # Connector table
    op.create_table(
        "connector",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("connector_type", sa.String(50), nullable=False),
        sa.Column("version", sa.String(50), nullable=False, server_default=sa.text("'1.0.0'")),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("capabilities", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("config_schema", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("default_config", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("auth_type", sa.String(50), nullable=False, server_default=sa.text("'none'")),
        sa.Column("auth_config", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("health_check_url", sa.String(500), nullable=True),
        sa.Column("last_health_check", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_healthy", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.text("true")),
        sa.Column("is_builtin", sa.Boolean, nullable=False, server_default=sa.text("false")),
        schema=SCHEMA,
    )
    op.create_index("ix_connector_tenant_type", "connector", ["tenant_id", "connector_type"], schema=SCHEMA)
    op.create_index("ix_connector_tenant_name", "connector", ["tenant_id", "name"], schema=SCHEMA)
    op.create_index("ix_connector_deleted_at", "connector", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_connector_is_deleted", "connector", ["is_deleted"], schema=SCHEMA)

    # Subscription table
    op.create_table(
        "subscription",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("connector_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.connector.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("config", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("selection_policy", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("filters", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("schedule_cron", sa.String(100), nullable=True),
        sa.Column("schedule_timezone", sa.String(50), nullable=False, server_default=sa.text("'UTC'")),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True, index=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'active'")),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("consecutive_failures", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("max_consecutive_failures", sa.Integer, nullable=False, server_default=sa.text("5")),
        sa.Column("total_runs", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("successful_runs", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("failed_runs", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("total_messages_ingested", sa.BigInteger, nullable=False, server_default=sa.text("0")),
        schema=SCHEMA,
    )
    op.create_index("ix_subscription_tenant_connector", "subscription", ["tenant_id", "connector_id"], schema=SCHEMA)
    op.create_index("ix_subscription_tenant_status", "subscription", ["tenant_id", "status"], schema=SCHEMA)
    op.create_index("ix_subscription_next_run", "subscription", ["next_run_at"], schema=SCHEMA)
    op.create_index("ix_subscription_deleted_at", "subscription", ["deleted_at"], schema=SCHEMA)
    op.create_index("ix_subscription_is_deleted", "subscription", ["is_deleted"], schema=SCHEMA)

    # IngestionJob table
    op.create_table(
        "ingestion_job",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.subscription.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("connector_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.connector.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("triggered_by", sa.String(50), nullable=False, server_default=sa.text("'schedule'")),
        sa.Column("trigger_ref", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_items", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("processed_items", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("successful_items", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("failed_items", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("new_contacts", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("new_chats", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("new_messages", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("new_media", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("updated_items", sa.Integer, nullable=False, server_default=sa.text("0")),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column("error_details", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("config_snapshot", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("worker_id", sa.String(100), nullable=True),
        schema=SCHEMA,
    )
    op.create_index("ix_ingestion_job_tenant_subscription", "ingestion_job", ["tenant_id", "subscription_id"], schema=SCHEMA)
    op.create_index("ix_ingestion_job_tenant_connector", "ingestion_job", ["tenant_id", "connector_id"], schema=SCHEMA)
    op.create_index("ix_ingestion_job_status", "ingestion_job", ["tenant_id", "status"], schema=SCHEMA)
    op.create_index("ix_ingestion_job_started", "ingestion_job", ["started_at"], schema=SCHEMA)

    # =============================================================================
    # Audit & Compliance Tables
    # =============================================================================

    # AuditLog table
    op.create_table(
        "audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        sa.Column("tenant_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.tenant.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.user.id", ondelete="SET NULL"), nullable=True, index=True),
        sa.Column("api_key_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.api_key.id", ondelete="SET NULL"), nullable=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), sa.ForeignKey(f"{SCHEMA}.session.id", ondelete="SET NULL"), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text, nullable=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("old_values", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("new_values", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("changed_fields", postgresql.JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=True, index=True),
        sa.Column("request_id", sa.String(100), nullable=True),
        sa.Column("endpoint", sa.String(255), nullable=True),
        sa.Column("method", sa.String(10), nullable=True),
        sa.Column("status_code", sa.Integer, nullable=True),
        sa.Column("metadata", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        schema=SCHEMA,
    )
    op.create_index("ix_audit_log_tenant_time", "audit_log", ["tenant_id", "created_at"], schema=SCHEMA)
    op.create_index("ix_audit_log_tenant_user", "audit_log", ["tenant_id", "user_id"], schema=SCHEMA)
    op.create_index("ix_audit_log_tenant_action", "audit_log", ["tenant_id", "action"], schema=SCHEMA)
    op.create_index("ix_audit_log_tenant_resource", "audit_log", ["tenant_id", "resource_type", "resource_id"], schema=SCHEMA)
    op.create_index("ix_audit_log_correlation", "audit_log", ["correlation_id"], schema=SCHEMA)
    op.create_check_constraint(
        "ck_audit_log_created_at",
        "audit_log",
        "created_at IS NOT NULL",
        schema=SCHEMA,
    )


def downgrade() -> None:
    # Drop tables in reverse dependency order
    op.drop_table("audit_log", schema=SCHEMA)
    op.drop_table("ingestion_job", schema=SCHEMA)
    op.drop_table("subscription", schema=SCHEMA)
    op.drop_table("connector", schema=SCHEMA)
    op.drop_table("media", schema=SCHEMA)
    op.drop_table("message", schema=SCHEMA)
    op.drop_table("chat_participant", schema=SCHEMA)
    op.drop_table("chat", schema=SCHEMA)
    op.drop_table("contact", schema=SCHEMA)
    op.drop_table("session", schema=SCHEMA)
    op.drop_table("api_key", schema=SCHEMA)
    op.drop_table("user", schema=SCHEMA)
    op.drop_table("tenant", schema=SCHEMA)

    # Drop extensions (only if no other schemas use them)
    # op.execute('DROP EXTENSION IF EXISTS "pgcrypto" CASCADE')
    # op.execute('DROP EXTENSION IF EXISTS "pg_trgm" CASCADE')
    # op.execute('DROP EXTENSION IF EXISTS "btree_gin" CASCADE')
    # op.execute('DROP EXTENSION IF EXISTS "btree_gist" CASCADE')
    # op.execute('DROP EXTENSION IF EXISTS "uuid-ossp" CASCADE')

    # Drop schema
    op.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
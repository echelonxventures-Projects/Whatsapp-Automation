"""
Search Vectors and Functions Migration for WhatsApp Automation Platform

Adds full-text search vectors, triggers, and utility functions for
message search, contact search, and analytics.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20240102_000000"
down_revision: Union[str, None] = "20240101_000000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "whatsapp"


def upgrade() -> None:
    # =============================================================================
    # Add search_vector column to message table (if not exists from initial)
    # =============================================================================
    op.add_column(
        "message",
        sa.Column("search_vector", postgresql.TSVECTOR, nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_message_search_vector",
        "message",
        ["search_vector"],
        postgresql_using="gin",
        schema=SCHEMA,
    )

    # Add search_vector to contact table
    op.add_column(
        "contact",
        sa.Column("search_vector", postgresql.TSVECTOR, nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_contact_search_vector",
        "contact",
        ["search_vector"],
        postgresql_using="gin",
        schema=SCHEMA,
    )

    # Add search_vector to chat table
    op.add_column(
        "chat",
        sa.Column("search_vector", postgresql.TSVECTOR, nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        "ix_chat_search_vector",
        "chat",
        ["search_vector"],
        postgresql_using="gin",
        schema=SCHEMA,
    )

    # =============================================================================
    # Create search vector update functions
    # =============================================================================

    # Function to update message search vector
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.update_message_search_vector()
    RETURNS trigger AS $$
    BEGIN
        NEW.search_vector :=
            setweight(to_tsvector('english', COALESCE(NEW.text, '')), 'A') ||
            setweight(to_tsvector('english', COALESCE(NEW.wa_message_id, '')), 'B') ||
            setweight(to_tsvector('english', COALESCE(NEW.wa_chat_id, '')), 'B') ||
            setweight(to_tsvector('english', COALESCE(NEW.sync_source, '')), 'C');
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql IMMUTABLE;
    """)

    # Trigger for message search vector
    op.execute(f"""
    CREATE TRIGGER message_search_vector_update
    BEFORE INSERT OR UPDATE ON {SCHEMA}.message
    FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.update_message_search_vector();
    """)

    # Function to update contact search vector
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.update_contact_search_vector()
    RETURNS trigger AS $$
    BEGIN
        NEW.search_vector :=
            setweight(to_tsvector('english', COALESCE(NEW.name, '')), 'A') ||
            setweight(to_tsvector('english', COALESCE(NEW.push_name, '')), 'A') ||
            setweight(to_tsvector('english', COALESCE(NEW.phone_normalized, '')), 'B') ||
            setweight(to_tsvector('english', COALESCE(NEW.wa_id, '')), 'B') ||
            setweight(to_tsvector('english', COALESCE(NEW.about, '')), 'C');
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql IMMUTABLE;
    """)

    # Trigger for contact search vector
    op.execute(f"""
    CREATE TRIGGER contact_search_vector_update
    BEFORE INSERT OR UPDATE ON {SCHEMA}.contact
    FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.update_contact_search_vector();
    """)

    # Function to update chat search vector
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.update_chat_search_vector()
    RETURNS trigger AS $$
    BEGIN
        NEW.search_vector :=
            setweight(to_tsvector('english', COALESCE(NEW.name, '')), 'A') ||
            setweight(to_tsvector('english', COALESCE(NEW.description, '')), 'B') ||
            setweight(to_tsvector('english', COALESCE(NEW.wa_id, '')), 'B');
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql IMMUTABLE;
    """)

    # Trigger for chat search vector
    op.execute(f"""
    CREATE TRIGGER chat_search_vector_update
    BEFORE INSERT OR UPDATE ON {SCHEMA}.chat
    FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.update_chat_search_vector();
    """)

    # =============================================================================
    # Create utility functions
    # =============================================================================

    # Function to search messages with full-text search
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.search_messages(
        p_tenant_id UUID,
        p_query TEXT,
        p_chat_id UUID DEFAULT NULL,
        p_sender_id UUID DEFAULT NULL,
        p_message_type TEXT DEFAULT NULL,
        p_direction TEXT DEFAULT NULL,
        p_date_from TIMESTAMPTZ DEFAULT NULL,
        p_date_to TIMESTAMPTZ DEFAULT NULL,
        p_limit INTEGER DEFAULT 50,
        p_offset INTEGER DEFAULT 0
    )
    RETURNS TABLE (
        id UUID,
        chat_id UUID,
        sender_id UUID,
        text TEXT,
        message_type TEXT,
        direction TEXT,
        timestamp TIMESTAMPTZ,
        rank REAL
    ) AS $$
    BEGIN
        RETURN QUERY
        SELECT
            m.id,
            m.chat_id,
            m.sender_id,
            m.text,
            m.message_type,
            m.direction,
            m.timestamp,
            ts_rank_cd(m.search_vector, plainto_tsquery('english', p_query)) AS rank
        FROM {SCHEMA}.message m
        WHERE m.tenant_id = p_tenant_id
          AND m.is_deleted = FALSE
          AND m.search_vector @@ plainto_tsquery('english', p_query)
          AND (p_chat_id IS NULL OR m.chat_id = p_chat_id)
          AND (p_sender_id IS NULL OR m.sender_id = p_sender_id)
          AND (p_message_type IS NULL OR m.message_type = p_message_type)
          AND (p_direction IS NULL OR m.direction = p_direction)
          AND (p_date_from IS NULL OR m.timestamp >= p_date_from)
          AND (p_date_to IS NULL OR m.timestamp <= p_date_to)
        ORDER BY rank DESC, m.timestamp DESC
        LIMIT p_limit OFFSET p_offset;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to search contacts
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.search_contacts(
        p_tenant_id UUID,
        p_query TEXT,
        p_contact_type TEXT DEFAULT NULL,
        p_limit INTEGER DEFAULT 50,
        p_offset INTEGER DEFAULT 0
    )
    RETURNS TABLE (
        id UUID,
        wa_id TEXT,
        phone_normalized TEXT,
        name TEXT,
        push_name TEXT,
        contact_type TEXT,
        rank REAL
    ) AS $$
    BEGIN
        RETURN QUERY
        SELECT
            c.id,
            c.wa_id,
            c.phone_normalized,
            c.name,
            c.push_name,
            c.contact_type,
            ts_rank_cd(c.search_vector, plainto_tsquery('english', p_query)) AS rank
        FROM {SCHEMA}.contact c
        WHERE c.tenant_id = p_tenant_id
          AND c.is_deleted = FALSE
          AND c.search_vector @@ plainto_tsquery('english', p_query)
          AND (p_contact_type IS NULL OR c.contact_type = p_contact_type)
        ORDER BY rank DESC, c.name NULLS LAST
        LIMIT p_limit OFFSET p_offset;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to search chats
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.search_chats(
        p_tenant_id UUID,
        p_query TEXT,
        p_chat_type TEXT DEFAULT NULL,
        p_limit INTEGER DEFAULT 50,
        p_offset INTEGER DEFAULT 0
    )
    RETURNS TABLE (
        id UUID,
        wa_id TEXT,
        name TEXT,
        chat_type TEXT,
        last_message_at TIMESTAMPTZ,
        message_count BIGINT,
        rank REAL
    ) AS $$
    BEGIN
        RETURN QUERY
        SELECT
            c.id,
            c.wa_id,
            c.name,
            c.chat_type,
            c.last_message_at,
            c.message_count,
            ts_rank_cd(c.search_vector, plainto_tsquery('english', p_query)) AS rank
        FROM {SCHEMA}.chat c
        WHERE c.tenant_id = p_tenant_id
          AND c.is_deleted = FALSE
          AND c.search_vector @@ plainto_tsquery('english', p_query)
          AND (p_chat_type IS NULL OR c.chat_type = p_chat_type)
        ORDER BY rank DESC, c.last_message_at DESC NULLS LAST
        LIMIT p_limit OFFSET p_offset;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to get message thread (message + replies)
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.get_message_thread(
        p_message_id UUID,
        p_depth INTEGER DEFAULT 3
    )
    RETURNS TABLE (
        id UUID,
        chat_id UUID,
        sender_id UUID,
        text TEXT,
        message_type TEXT,
        direction TEXT,
        timestamp TIMESTAMPTZ,
        reply_depth INTEGER
    ) AS $$
    DECLARE
        current_id UUID := p_message_id;
        current_depth INTEGER := 0;
    BEGIN
        -- Get the root message and walk up to find thread start
        WHILE current_id IS NOT NULL AND current_depth < p_depth LOOP
            RETURN QUERY
            SELECT
                m.id,
                m.chat_id,
                m.sender_id,
                m.text,
                m.message_type,
                m.direction,
                m.timestamp,
                current_depth
            FROM {SCHEMA}.message m
            WHERE m.id = current_id;

            SELECT reply_to_message_id INTO current_id
            FROM {SCHEMA}.message
            WHERE id = current_id;

            current_depth := current_depth + 1;
        END LOOP;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to get chat statistics
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.get_chat_stats(
        p_tenant_id UUID,
        p_chat_id UUID DEFAULT NULL,
        p_date_from TIMESTAMPTZ DEFAULT NULL,
        p_date_to TIMESTAMPTZ DEFAULT NULL
    )
    RETURNS TABLE (
        chat_id UUID,
        total_messages BIGINT,
        inbound_messages BIGINT,
        outbound_messages BIGINT,
        media_messages BIGINT,
        unique_senders BIGINT,
        date_from TIMESTAMPTZ,
        date_to TIMESTAMPTZ
    ) AS $$
    BEGIN
        RETURN QUERY
        SELECT
            m.chat_id,
            COUNT(*) AS total_messages,
            COUNT(*) FILTER (WHERE m.direction = 'inbound') AS inbound_messages,
            COUNT(*) FILTER (WHERE m.direction = 'outbound') AS outbound_messages,
            COUNT(*) FILTER (WHERE m.media_id IS NOT NULL) AS media_messages,
            COUNT(DISTINCT m.sender_id) AS unique_senders,
            p_date_from AS date_from,
            p_date_to AS date_to
        FROM {SCHEMA}.message m
        WHERE m.tenant_id = p_tenant_id
          AND m.is_deleted = FALSE
          AND (p_chat_id IS NULL OR m.chat_id = p_chat_id)
          AND (p_date_from IS NULL OR m.timestamp >= p_date_from)
          AND (p_date_to IS NULL OR m.timestamp <= p_date_to)
        GROUP BY m.chat_id;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to get contact statistics
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.get_contact_stats(
        p_tenant_id UUID,
        p_contact_id UUID DEFAULT NULL,
        p_date_from TIMESTAMPTZ DEFAULT NULL,
        p_date_to TIMESTAMPTZ DEFAULT NULL
    )
    RETURNS TABLE (
        contact_id UUID,
        sent_messages BIGINT,
        received_messages BIGINT,
        media_shared BIGINT,
        chats_participated BIGINT,
        first_message_at TIMESTAMPTZ,
        last_message_at TIMESTAMPTZ
    ) AS $$
    BEGIN
        RETURN QUERY
        SELECT
            m.sender_id AS contact_id,
            COUNT(*) FILTER (WHERE m.direction = 'outbound') AS sent_messages,
            COUNT(*) FILTER (WHERE m.direction = 'inbound') AS received_messages,
            COUNT(*) FILTER (WHERE m.media_id IS NOT NULL) AS media_shared,
            COUNT(DISTINCT m.chat_id) AS chats_participated,
            MIN(m.timestamp) AS first_message_at,
            MAX(m.timestamp) AS last_message_at
        FROM {SCHEMA}.message m
        WHERE m.tenant_id = p_tenant_id
          AND m.is_deleted = FALSE
          AND m.sender_id IS NOT NULL
          AND (p_contact_id IS NULL OR m.sender_id = p_contact_id)
          AND (p_date_from IS NULL OR m.timestamp >= p_date_from)
          AND (p_date_to IS NULL OR m.timestamp <= p_date_to)
        GROUP BY m.sender_id;
    END;
    $$ LANGUAGE plpgsql STABLE;
    """)

    # Function to update chat message counts
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.update_chat_counters()
    RETURNS trigger AS $$
    BEGIN
        IF TG_OP = 'INSERT' THEN
            UPDATE {SCHEMA}.chat
            SET message_count = message_count + 1,
                last_message_at = GREATEST(last_message_at, NEW.timestamp),
                unread_count = CASE
                    WHEN NEW.direction = 'inbound' THEN unread_count + 1
                    ELSE unread_count
                END
            WHERE id = NEW.chat_id;
            RETURN NEW;
        ELSIF TG_OP = 'DELETE' THEN
            UPDATE {SCHEMA}.chat
            SET message_count = message_count - 1
            WHERE id = OLD.chat_id;
            RETURN OLD;
        END IF;
        RETURN NULL;
    END;
    $$ LANGUAGE plpgsql;
    """)

    # Trigger for chat counters
    op.execute(f"""
    CREATE TRIGGER message_chat_counters
    AFTER INSERT OR DELETE ON {SCHEMA}.message
    FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.update_chat_counters();
    """)

    # Function to maintain updated_at timestamp
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.update_updated_at_column()
    RETURNS trigger AS $$
    BEGIN
        NEW.updated_at := NOW();
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql;
    """)

    # Apply updated_at trigger to all tables
    for table in [
        "tenant", "user", "api_key", "session",
        "contact", "chat", "chat_participant", "message", "media",
        "connector", "subscription", "ingestion_job", "audit_log"
    ]:
        op.execute(f"""
        DROP TRIGGER IF EXISTS update_{table}_updated_at ON {SCHEMA}.{table};
        CREATE TRIGGER update_{table}_updated_at
        BEFORE UPDATE ON {SCHEMA}.{table}
        FOR EACH ROW EXECUTE FUNCTION {SCHEMA}.update_updated_at_column();
        """)

    # =============================================================================
    # Backfill search vectors for existing data
    # =============================================================================
    op.execute(f"""
    UPDATE {SCHEMA}.message
    SET search_vector = {SCHEMA}.update_message_search_vector()::tsvector
    WHERE search_vector IS NULL;
    """)

    op.execute(f"""
    UPDATE {SCHEMA}.contact
    SET search_vector = {SCHEMA}.update_contact_search_vector()::tsvector
    WHERE search_vector IS NULL;
    """)

    op.execute(f"""
    UPDATE {SCHEMA}.chat
    SET search_vector = {SCHEMA}.update_chat_search_vector()::tsvector
    WHERE search_vector IS NULL;
    """)


def downgrade() -> None:
    # Drop triggers
    op.execute(f"DROP TRIGGER IF EXISTS message_search_vector_update ON {SCHEMA}.message;")
    op.execute(f"DROP TRIGGER IF EXISTS contact_search_vector_update ON {SCHEMA}.contact;")
    op.execute(f"DROP TRIGGER IF EXISTS chat_search_vector_update ON {SCHEMA}.chat;")
    op.execute(f"DROP TRIGGER IF EXISTS message_chat_counters ON {SCHEMA}.message;")

    for table in [
        "tenant", "user", "api_key", "session",
        "contact", "chat", "chat_participant", "message", "media",
        "connector", "subscription", "ingestion_job", "audit_log"
    ]:
        op.execute(f"DROP TRIGGER IF EXISTS update_{table}_updated_at ON {SCHEMA}.{table};")

    # Drop functions
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.update_message_search_vector();")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.update_contact_search_vector();")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.update_chat_search_vector();")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.search_messages;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.search_contacts;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.search_chats;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.get_message_thread;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.get_chat_stats;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.get_contact_stats;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.update_chat_counters;")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.update_updated_at_column;")

    # Drop indexes
    op.drop_index("ix_message_search_vector", "message", schema=SCHEMA)
    op.drop_index("ix_contact_search_vector", "contact", schema=SCHEMA)
    op.drop_index("ix_chat_search_vector", "chat", schema=SCHEMA)

    # Drop columns
    op.drop_column("message", "search_vector", schema=SCHEMA)
    op.drop_column("contact", "search_vector", schema=SCHEMA)
    op.drop_column("chat", "search_vector", schema=SCHEMA)
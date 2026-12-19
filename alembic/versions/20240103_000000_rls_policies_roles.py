"""
Row Level Security (RLS) Policies and Roles Migration for WhatsApp Automation Platform

Creates database roles and enables RLS policies for multi-tenant isolation.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20240103_000000"
down_revision: Union[str, None] = "20240102_000000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA = "whatsapp"


def upgrade() -> None:
    # =============================================================================
    # Create database roles
    # =============================================================================

    # Role for application users (read/write access to their tenant's data)
    op.execute(f"""
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'app_user') THEN
            CREATE ROLE app_user NOLOGIN;
        END IF;
    END
    $$;
    """)

    # Role for analytics/read-only access
    op.execute(f"""
    DO $$
    BEGIN
        IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'analytics_readonly') THEN
            CREATE ROLE analytics_readonly NOLOGIN;
        END IF;
    END
    $$;
    """)

    # =============================================================================
    # Grant schema usage
    # =============================================================================
    op.execute(f"GRANT USAGE ON SCHEMA {SCHEMA} TO app_user;")
    op.execute(f"GRANT USAGE ON SCHEMA {SCHEMA} TO analytics_readonly;")

    # =============================================================================
    # Enable RLS on all tenant-isolated tables
    # =============================================================================
    tables_with_tenant = [
        "user", "api_key", "session",
        "contact", "chat", "chat_participant", "message", "media",
        "connector", "subscription", "ingestion_job", "audit_log"
    ]

    for table in tables_with_tenant:
        op.execute(f"ALTER TABLE {SCHEMA}.{table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {SCHEMA}.{table} FORCE ROW LEVEL SECURITY;")

    # Tenant table - special handling (no tenant_id column)
    op.execute(f"ALTER TABLE {SCHEMA}.tenant ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {SCHEMA}.tenant FORCE ROW LEVEL SECURITY;")

    # =============================================================================
    # Create RLS policies using current_setting for tenant isolation
    # =============================================================================

    # Helper function to create tenant isolation policy
    def create_tenant_policy(table: str, policy_name: str = None):
        if policy_name is None:
            policy_name = f"{table}_tenant_isolation"
        op.execute(f"""
        CREATE POLICY {policy_name} ON {SCHEMA}.{table}
        FOR ALL TO app_user
        USING (tenant_id = current_setting('app.current_tenant_id')::UUID)
        WITH CHECK (tenant_id = current_setting('app.current_tenant_id')::UUID);
        """)

    # Apply to all tenant-isolated tables
    for table in tables_with_tenant:
        create_tenant_policy(table)

    # Tenant table policy - users can only see their own tenant
    op.execute(f"""
    CREATE POLICY tenant_self_access ON {SCHEMA}.tenant
    FOR SELECT TO app_user
    USING (id = current_setting('app.current_tenant_id')::UUID);
    """)

    # =============================================================================
    # Grant table permissions to app_user
    # =============================================================================
    all_tables = tables_with_tenant + ["tenant"]
    for table in all_tables:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {SCHEMA}.{table} TO app_user;")

    # Grant sequence permissions
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA {SCHEMA} TO app_user;")

    # =============================================================================
    # Analytics read-only policies
    # =============================================================================
    analytics_tables = [
        "contact", "chat", "chat_participant", "message", "media",
        "subscription", "connector", "ingestion_job", "audit_log"
    ]

    for table in analytics_tables:
        op.execute(f"""
        CREATE POLICY {table}_analytics_read ON {SCHEMA}.{table}
        FOR SELECT TO analytics_readonly
        USING (true);
        """)

    # Analytics can read tenant info too
    op.execute(f"""
    CREATE POLICY tenant_analytics_read ON {SCHEMA}.tenant
    FOR SELECT TO analytics_readonly
    USING (true);
    """)

    # Grant select only
    for table in analytics_tables + ["tenant"]:
        op.execute(f"GRANT SELECT ON {SCHEMA}.{table} TO analytics_readonly;")

    # =============================================================================
    # Create helper functions for setting tenant context
    # =============================================================================

    # Function to set current tenant context
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.set_tenant_context(p_tenant_id UUID)
    RETURNS VOID AS $$
    BEGIN
        PERFORM set_config('app.current_tenant_id', p_tenant_id::TEXT, FALSE);
    END;
    $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    # Function to get current tenant context
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.get_tenant_context()
    RETURNS UUID AS $$
    BEGIN
        RETURN current_setting('app.current_tenant_id')::UUID;
    EXCEPTION
        WHEN OTHERS THEN
            RETURN NULL;
    END;
    $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    # Function to clear tenant context
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.clear_tenant_context()
    RETURNS VOID AS $$
    BEGIN
        PERFORM set_config('app.current_tenant_id', '', FALSE);
    END;
    $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    # Grant execute on helper functions
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.set_tenant_context(UUID) TO app_user;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.get_tenant_context() TO app_user;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.clear_tenant_context() TO app_user;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.set_tenant_context(UUID) TO analytics_readonly;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.get_tenant_context() TO analytics_readonly;")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.clear_tenant_context() TO analytics_readonly;")

    # =============================================================================
    # Create RLS bypass function for admin operations
    # =============================================================================
    op.execute(f"""
    CREATE OR REPLACE FUNCTION {SCHEMA}.bypass_rls(p_tenant_id UUID, p_query TEXT)
    RETURNS SETOF RECORD AS $$
    DECLARE
        old_tenant TEXT;
    BEGIN
        -- Save current tenant context
        old_tenant := current_setting('app.current_tenant_id', TRUE);

        -- Set new tenant context
        PERFORM set_config('app.current_tenant_id', p_tenant_id::TEXT, FALSE);

        -- Execute query
        RETURN QUERY EXECUTE p_query;

        -- Restore old context
        IF old_tenant != '' THEN
            PERFORM set_config('app.current_tenant_id', old_tenant, FALSE);
        ELSE
            PERFORM set_config('app.current_tenant_id', '', FALSE);
        END IF;
    END;
    $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.bypass_rls(UUID, TEXT) TO app_user;")

    # =============================================================================
    # Create audit log immutable policy (no updates/deletes)
    # =============================================================================
    op.execute(f"""
    CREATE POLICY audit_log_immutable ON {SCHEMA}.audit_log
    FOR ALL TO app_user
    USING (tenant_id = current_setting('app.current_tenant_id')::UUID)
    WITH CHECK (
        tenant_id = current_setting('app.current_tenant_id')::UUID
        AND (TG_OP = 'INSERT')  -- Only allow inserts
    );
    """)

    # Drop the previous audit_log policy and replace with immutable one
    op.execute(f"DROP POLICY IF EXISTS audit_log_tenant_isolation ON {SCHEMA}.audit_log;")

    # =============================================================================
    # Create policy for soft delete protection
    # =============================================================================
    soft_delete_tables = ["user", "api_key", "contact", "chat", "message", "media", "connector", "subscription"]

    for table in soft_delete_tables:
        op.execute(f"""
        CREATE POLICY {table}_soft_delete_protection ON {SCHEMA}.{table}
        FOR UPDATE TO app_user
        USING (tenant_id = current_setting('app.current_tenant_id')::UUID)
        WITH CHECK (
            tenant_id = current_setting('app.current_tenant_id')::UUID
            AND (is_deleted = FALSE OR OLD.is_deleted = FALSE)  -- Can't undelete
        );
        """)

    # =============================================================================
    # Set default privileges for future tables
    # =============================================================================
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT SELECT ON TABLES TO analytics_readonly;")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT USAGE, SELECT ON SEQUENCES TO app_user;")

    # =============================================================================
    # Create view for tenant-aware queries (optional convenience)
    # =============================================================================
    op.execute(f"""
    CREATE OR REPLACE VIEW {SCHEMA}.v_current_tenant AS
    SELECT current_setting('app.current_tenant_id')::UUID AS tenant_id;
    """)

    op.execute(f"GRANT SELECT ON {SCHEMA}.v_current_tenant TO app_user, analytics_readonly;")


def downgrade() -> None:
    # Drop view
    op.execute(f"DROP VIEW IF EXISTS {SCHEMA}.v_current_tenant;")

    # Drop helper functions
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.set_tenant_context(UUID);")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.get_tenant_context();")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.clear_tenant_context();")
    op.execute(f"DROP FUNCTION IF EXISTS {SCHEMA}.bypass_rls(UUID, TEXT);")

    # Drop policies
    tables_with_tenant = [
        "user", "api_key", "session",
        "contact", "chat", "chat_participant", "message", "media",
        "connector", "subscription", "ingestion_job", "audit_log"
    ]

    for table in tables_with_tenant:
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {SCHEMA}.{table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_analytics_read ON {SCHEMA}.{table};")
        if table in ["user", "api_key", "contact", "chat", "message", "media", "connector", "subscription"]:
            op.execute(f"DROP POLICY IF EXISTS {table}_soft_delete_protection ON {SCHEMA}.{table};")

    op.execute(f"DROP POLICY IF EXISTS tenant_self_access ON {SCHEMA}.tenant;")
    op.execute(f"DROP POLICY IF EXISTS tenant_analytics_read ON {SCHEMA}.tenant;")
    op.execute(f"DROP POLICY IF EXISTS audit_log_immutable ON {SCHEMA}.audit_log;")

    # Disable RLS
    for table in tables_with_tenant + ["tenant"]:
        op.execute(f"ALTER TABLE {SCHEMA}.{table} DISABLE ROW LEVEL SECURITY;")

    # Revoke permissions
    for table in tables_with_tenant + ["tenant"]:
        op.execute(f"REVOKE ALL ON {SCHEMA}.{table} FROM app_user;")
        op.execute(f"REVOKE ALL ON {SCHEMA}.{table} FROM analytics_readonly;")

    op.execute(f"REVOKE USAGE ON SCHEMA {SCHEMA} FROM app_user;")
    op.execute(f"REVOKE USAGE ON SCHEMA {SCHEMA} FROM analytics_readonly;")

    # Drop default privileges
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} REVOKE ALL ON TABLES FROM app_user;")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} REVOKE ALL ON TABLES FROM analytics_readonly;")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} REVOKE ALL ON SEQUENCES FROM app_user;")

    # Drop roles
    op.execute("DROP ROLE IF EXISTS app_user;")
    op.execute("DROP ROLE IF EXISTS analytics_readonly;")
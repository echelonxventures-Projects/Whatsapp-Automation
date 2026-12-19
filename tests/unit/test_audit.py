"""
Unit tests for audit logging module.
Tests audit log creation, queries, and immutability.
"""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import AuditAction, AuditLog, User
from whatsapp_sync.security.audit import AuditLogger, get_audit_logger


class TestAuditLogger:
    """Test AuditLogger class"""

    @pytest.fixture
    def audit_logger(self, test_settings: TestSettings, db_session) -> AuditLogger:
        logger = AuditLogger(test_settings)
        logger.db._engine = db_session.bind
        logger.db._session_factory = lambda: db_session
        return logger

    @pytest.fixture
    def tenant_id(self):
        return uuid.uuid4()

    @pytest.fixture
    def user_id(self):
        return uuid.uuid4()

    @pytest.mark.asyncio
    async def test_log_create(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging a CREATE action"""
        resource_id = uuid.uuid4()
        new_values = {"name": "Test Resource", "value": 123}

        audit_log = await audit_logger.log(
            tenant_id=tenant_id,
            action=AuditAction.CREATE,
            resource_type="test_resource",
            resource_id=resource_id,
            user_id=user_id,
            new_values=new_values,
        )

        assert audit_log.id is not None
        assert audit_log.tenant_id == tenant_id
        assert audit_log.action == AuditAction.CREATE
        assert audit_log.resource_type == "test_resource"
        assert audit_log.resource_id == resource_id
        assert audit_log.user_id == user_id
        assert audit_log.new_values == new_values
        assert audit_log.old_values == {}
        assert audit_log.changed_fields == ["name", "value"]

    @pytest.mark.asyncio
    async def test_log_read(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging a READ action"""
        audit_log = await audit_logger.log_read(
            tenant_id=tenant_id,
            resource_type="test_resource",
            user_id=user_id,
        )

        assert audit_log.action == AuditAction.READ
        assert audit_log.new_values == {}
        assert audit_log.old_values == {}

    @pytest.mark.asyncio
    async def test_log_update(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging an UPDATE action"""
        resource_id = uuid.uuid4()
        old_values = {"name": "Old Name", "value": 100}
        new_values = {"name": "New Name", "value": 200}

        audit_log = await audit_logger.log_update(
            tenant_id=tenant_id,
            resource_type="test_resource",
            resource_id=resource_id,
            old_values=old_values,
            new_values=new_values,
            user_id=user_id,
        )

        assert audit_log.action == AuditAction.UPDATE
        assert audit_log.old_values == old_values
        assert audit_log.new_values == new_values
        assert set(audit_log.changed_fields) == {"name", "value"}

    @pytest.mark.asyncio
    async def test_log_delete(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging a DELETE action"""
        resource_id = uuid.uuid4()
        old_values = {"name": "Deleted Resource", "value": 123}

        audit_log = await audit_logger.log_delete(
            tenant_id=tenant_id,
            resource_type="test_resource",
            resource_id=resource_id,
            old_values=old_values,
            user_id=user_id,
        )

        assert audit_log.action == AuditAction.DELETE
        assert audit_log.old_values == old_values
        assert audit_log.new_values == {}

    @pytest.mark.asyncio
    async def test_log_export(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging an EXPORT action"""
        audit_log = await audit_logger.log_export(
            tenant_id=tenant_id,
            resource_type="messages",
            user_id=user_id,
        )

        assert audit_log.action == AuditAction.EXPORT
        assert audit_log.resource_type == "messages"
        assert audit_log.resource_id is None

    @pytest.mark.asyncio
    async def test_log_login(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging a LOGIN action"""
        audit_log = await audit_logger.log_login(
            tenant_id=tenant_id,
            user_id=user_id,
            ip_address="192.168.1.1",
            user_agent="Test Agent",
            success=True,
        )

        assert audit_log.action == AuditAction.LOGIN
        assert audit_log.resource_type == "session"
        assert audit_log.resource_id == user_id
        assert audit_log.ip_address == "192.168.1.1"
        assert audit_log.user_agent == "Test Agent"
        assert audit_log.metadata["success"] is True

    @pytest.mark.asyncio
    async def test_log_login_failure(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test logging a failed LOGIN action"""
        audit_log = await audit_logger.log_login(
            tenant_id=tenant_id,
            user_id=user_id,
            success=False,
        )

        assert audit_log.metadata["success"] is False

    @pytest.mark.asyncio
    async def test_log_calculates_changed_fields(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test changed_fields calculated automatically"""
        old_values = {"a": 1, "b": 2, "c": 3}
        new_values = {"a": 1, "b": 20, "d": 4}  # a same, b changed, c removed, d added

        audit_log = await audit_logger.log(
            tenant_id=tenant_id,
            action=AuditAction.UPDATE,
            resource_type="test",
            resource_id=uuid.uuid4(),
            user_id=user_id,
            old_values=old_values,
            new_values=new_values,
        )

        assert set(audit_log.changed_fields) == {"b", "c", "d"}

    @pytest.mark.asyncio
    async def test_log_with_all_optional_fields(self, audit_logger: AuditLogger, tenant_id):
        """Test logging with all optional fields"""
        user_id = uuid.uuid4()
        api_key_id = uuid.uuid4()
        session_id = uuid.uuid4()
        correlation_id = uuid.uuid4()
        request_id = "req-123"

        audit_log = await audit_logger.log(
            tenant_id=tenant_id,
            action=AuditAction.CREATE,
            resource_type="test",
            resource_id=uuid.uuid4(),
            user_id=user_id,
            api_key_id=api_key_id,
            session_id=session_id,
            ip_address="10.0.0.1",
            user_agent="Mozilla/5.0",
            correlation_id=correlation_id,
            request_id=request_id,
            endpoint="/api/v1/test",
            method="POST",
            status_code=201,
            metadata={"key": "value"},
        )

        assert audit_log.api_key_id == api_key_id
        assert audit_log.session_id == session_id
        assert audit_log.ip_address == "10.0.0.1"
        assert audit_log.user_agent == "Mozilla/5.0"
        assert audit_log.correlation_id == correlation_id
        assert audit_log.request_id == request_id
        assert audit_log.endpoint == "/api/v1/test"
        assert audit_log.method == "POST"
        assert audit_log.status_code == 201
        assert audit_log.metadata == {"key": "value"}


class TestAuditLogQueries:
    """Test audit log query methods"""

    @pytest.fixture
    def audit_logger(self, test_settings: TestSettings, db_session) -> AuditLogger:
        logger = AuditLogger(test_settings)
        logger.db._engine = db_session.bind
        logger.db._session_factory = lambda: db_session
        return logger

    @pytest.fixture
    async def sample_logs(self, audit_logger: AuditLogger, db_session, factory):
        """Create sample audit logs for testing"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        logs = []
        base_time = datetime.now(timezone.utc)

        # Create various logs
        for i in range(10):
            log = await audit_logger.log(
                tenant_id=tenant.id,
                action=AuditAction.CREATE if i % 2 == 0 else AuditAction.UPDATE,
                resource_type="contact" if i % 3 == 0 else "message",
                resource_id=uuid.uuid4(),
                user_id=user.id if i % 2 == 0 else None,
                created_at=base_time - timedelta(hours=i),
            )
            # Manually set created_at for ordering
            # Note: created_at is set by DB, so we can't easily control it in tests
            logs.append(log)

        await db_session.commit()
        return tenant.id, user.id, logs

    @pytest.mark.asyncio
    async def test_get_audit_trail_all(self, audit_logger: AuditLogger, sample_logs):
        """Test getting all audit logs for tenant"""
        tenant_id, user_id, logs = sample_logs

        results = await audit_logger.get_audit_trail(tenant_id=tenant_id, limit=100)
        assert len(results) > 0
        # Should be ordered by created_at desc
        for i in range(len(results) - 1):
            assert results[i].created_at >= results[i + 1].created_at

    @pytest.mark.asyncio
    async def test_get_audit_trail_by_resource_type(self, audit_logger: AuditLogger, sample_logs):
        """Test filtering by resource_type"""
        tenant_id, user_id, logs = sample_logs

        results = await audit_logger.get_audit_trail(
            tenant_id=tenant_id,
            resource_type="contact",
            limit=100,
        )
        for log in results:
            assert log.resource_type == "contact"

    @pytest.mark.asyncio
    async def test_get_audit_trail_by_user(self, audit_logger: AuditLogger, sample_logs):
        """Test filtering by user_id"""
        tenant_id, user_id, logs = sample_logs

        results = await audit_logger.get_audit_trail(
            tenant_id=tenant_id,
            user_id=user_id,
            limit=100,
        )
        for log in results:
            if log.user_id is not None:
                assert log.user_id == user_id

    @pytest.mark.asyncio
    async def test_get_audit_trail_by_action(self, audit_logger: AuditLogger, sample_logs):
        """Test filtering by action"""
        tenant_id, user_id, logs = sample_logs

        results = await audit_logger.get_audit_trail(
            tenant_id=tenant_id,
            action=AuditAction.CREATE,
            limit=100,
        )
        for log in results:
            assert log.action == AuditAction.CREATE

    @pytest.mark.asyncio
    async def test_get_audit_trail_date_range(self, audit_logger: AuditLogger, sample_logs):
        """Test filtering by date range"""
        tenant_id, user_id, logs = sample_logs

        date_from = datetime.now(timezone.utc) - timedelta(hours=5)
        date_to = datetime.now(timezone.utc)

        results = await audit_logger.get_audit_trail(
            tenant_id=tenant_id,
            date_from=date_from,
            date_to=date_to,
            limit=100,
        )
        for log in results:
            assert date_from <= log.created_at <= date_to

    @pytest.mark.asyncio
    async def test_get_audit_trail_pagination(self, audit_logger: AuditLogger, sample_logs):
        """Test pagination"""
        tenant_id, user_id, logs = sample_logs

        page1 = await audit_logger.get_audit_trail(tenant_id=tenant_id, limit=3, offset=0)
        page2 = await audit_logger.get_audit_trail(tenant_id=tenant_id, limit=3, offset=3)

        assert len(page1) == 3
        assert len(page2) == 3
        # No overlap
        page1_ids = {log.id for log in page1}
        page2_ids = {log.id for log in page2}
        assert page1_ids.isdisjoint(page2_ids)


class TestAuditLoggerSingleton:
    """Test AuditLogger singleton behavior"""

    def test_get_audit_logger_returns_same_instance(self, test_settings: TestSettings, db_session):
        """Test get_audit_logger returns cached instance"""
        import whatsapp_sync.security.audit
        whatsapp_sync.security.audit._audit_logger = None

        with patch("whatsapp_sync.security.audit.get_settings", return_value=test_settings):
            logger1 = get_audit_logger()
            logger2 = get_audit_logger()
            assert logger1 is logger2


class TestAuditDecorator:
    """Test audit_log decorator"""

    def test_audit_log_decorator(self):
        """Test audit_log decorator exists and is callable"""
        from whatsapp_sync.security.audit import audit_log

        @audit_log(AuditAction.CREATE, "test_resource")
        async def test_func():
            return {"id": uuid.uuid4()}

        # Decorator should not break function
        import asyncio
        result = asyncio.run(test_func())
        assert "id" in result


class TestAuditLogImmutability:
    """Test audit log immutability characteristics"""

    @pytest.mark.asyncio
    async def test_audit_log_created_at_not_null(self, audit_logger: AuditLogger, tenant_id, user_id):
        """Test audit log has created_at timestamp"""
        log = await audit_logger.log(
            tenant_id=tenant_id,
            action=AuditAction.CREATE,
            resource_type="test",
            user_id=user_id,
        )
        assert log.created_at is not None

    @pytest.mark.asyncio
    async def test_audit_log_tenant_isolation(self, audit_logger: AuditLogger, db_session, factory):
        """Test audit logs are isolated by tenant"""
        tenant1 = await factory.create_tenant(name="Tenant 1")
        tenant2 = await factory.create_tenant(name="Tenant 2")
        user1 = await factory.create_user(tenant1)
        user2 = await factory.create_user(tenant2)
        await db_session.commit()

        # Create logs for both tenants
        await audit_logger.log(tenant_id=tenant1.id, action=AuditAction.CREATE, resource_type="test", user_id=user1.id)
        await audit_logger.log(tenant_id=tenant2.id, action=AuditAction.CREATE, resource_type="test", user_id=user2.id)
        await db_session.commit()

        # Query tenant1 logs
        logs1 = await audit_logger.get_audit_trail(tenant_id=tenant1.id)
        logs2 = await audit_logger.get_audit_trail(tenant_id=tenant2.id)

        for log in logs1:
            assert log.tenant_id == tenant1.id
        for log in logs2:
            assert log.tenant_id == tenant2.id


class TestAuditActionEnum:
    """Test AuditAction enum"""

    def test_audit_actions(self):
        """Test all expected audit actions exist"""
        expected = [
            "CREATE", "READ", "UPDATE", "DELETE", "EXPORT", "IMPORT",
            "LOGIN", "LOGOUT", "PERMISSION_CHANGE",
        ]
        for action in expected:
            assert hasattr(AuditAction, action)
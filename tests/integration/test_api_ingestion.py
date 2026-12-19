"""
Integration tests for Ingestion API endpoints.
Tests connectors, subscriptions, and ingestion jobs.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import (
    Connector, ConnectorType, IngestionJob, IngestionStatus,
    Subscription, SubscriptionStatus, Tenant, User
)
from whatsapp_sync.security.auth import get_auth_manager
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector


class TestConnectors:
    """Test connector management"""

    @pytest.mark.asyncio
    async def test_list_connectors(self, authenticated_client: AsyncClient, factory):
        """Test listing connectors"""
        tenant = await factory.create_tenant()
        # Create some connectors
        for i in range(3):
            connector = Connector(
                tenant_id=tenant.id,
                name=f"Connector {i}",
                connector_type=ConnectorType.WHATSAPP_EXPORT,
                capabilities=["discover_chats", "fetch_messages"],
                config_schema={},
                default_config={},
                is_builtin=(i == 0),
            )
            factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/ingestion/connectors")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_get_connector(self, authenticated_client: AsyncClient, factory):
        """Test getting connector by ID"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages", "fetch_media"],
            config_schema={"type": "object", "properties": {"export_path": {"type": "string"}}},
            default_config={"export_path": "./exports"},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/ingestion/connectors/{connector.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(connector.id)
        assert data["name"] == "Test Connector"
        assert data["connector_type"] == "whatsapp_export"
        assert "fetch_media" in data["capabilities"]

    @pytest.mark.asyncio
    async def test_create_connector(self, authenticated_client: AsyncClient, factory):
        """Test creating a custom connector"""
        response = await authenticated_client.post(
            "/api/v1/ingestion/connectors",
            json={
                "name": "Custom Connector",
                "connector_type": "whatsapp_business_api",
                "capabilities": ["send_message", "receive_webhook"],
                "config_schema": {"type": "object", "properties": {"api_token": {"type": "string"}}},
                "default_config": {},
                "auth_type": "bearer_token",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Custom Connector"
        assert data["connector_type"] == "whatsapp_business_api"
        assert not data["is_builtin"]

    @pytest.mark.asyncio
    async def test_update_connector(self, authenticated_client: AsyncClient, factory):
        """Test updating a connector"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Original",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
        )
        factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/ingestion/connectors/{connector.id}",
            json={"name": "Updated", "is_active": False},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated"
        assert data["is_active"] is False

    @pytest.mark.asyncio
    async def test_delete_connector(self, authenticated_client: AsyncClient, factory):
        """Test deleting a connector"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="To Delete",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
        )
        factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/ingestion/connectors/{connector.id}")
        assert response.status_code == 204


class TestSubscriptions:
    """Test subscription management"""

    @pytest.mark.asyncio
    async def test_create_subscription(self, authenticated_client: AsyncClient, factory):
        """Test creating a subscription"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/ingestion/subscriptions",
            json={
                "connector_id": str(connector.id),
                "name": "Test Subscription",
                "config": {"export_path": "/exports", "media_path": "/media"},
                "selection_policy": {"include_chats": ["Family", "Work"]},
                "filters": {"message_types": ["text", "image"]},
                "schedule_cron": "0 * * * *",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Test Subscription"
        assert data["connector_id"] == str(connector.id)
        assert data["status"] == "active"
        assert data["config"]["export_path"] == "/exports"

    @pytest.mark.asyncio
    async def test_list_subscriptions(self, authenticated_client: AsyncClient, factory):
        """Test listing subscriptions"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        for i in range(3):
            sub = Subscription(
                tenant_id=tenant.id,
                connector_id=connector.id,
                name=f"Subscription {i}",
                config={},
                selection_policy={},
                filters={},
                status=SubscriptionStatus.ACTIVE if i < 2 else SubscriptionStatus.PAUSED,
            )
            factory.session.add(sub)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/ingestion/subscriptions")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_get_subscription(self, authenticated_client: AsyncClient, factory):
        """Test getting subscription by ID"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Test Subscription",
            config={"export_path": "/exports"},
            selection_policy={},
            filters={},
            schedule_cron="0 * * * *",
            status=SubscriptionStatus.ACTIVE,
        )
        factory.session.add(sub)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/ingestion/subscriptions/{sub.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test Subscription"
        assert data["schedule_cron"] == "0 * * * *"
        assert data["status"] == "active"

    @pytest.mark.asyncio
    async def test_update_subscription(self, authenticated_client: AsyncClient, factory):
        """Test updating a subscription"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Original",
            config={},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        factory.session.add(sub)
        await factory.session.commit()

        response = await authenticated_client.patch(
            f"/api/v1/ingestion/subscriptions/{sub.id}",
            json={
                "name": "Updated",
                "status": "paused",
                "config": {"export_path": "/new/path"},
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated"
        assert data["status"] == "paused"
        assert data["config"]["export_path"] == "/new/path"

    @pytest.mark.asyncio
    async def test_delete_subscription(self, authenticated_client: AsyncClient, factory):
        """Test deleting a subscription"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="To Delete",
            config={},
            selection_policy={},
            filters={},
        )
        factory.session.add(sub)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/ingestion/subscriptions/{sub.id}")
        assert response.status_code == 204


class TestIngestionJobs:
    """Test ingestion job management"""

    @pytest.mark.asyncio
    async def test_run_subscription_manually(self, authenticated_client: AsyncClient, factory):
        """Test manually triggering a subscription run"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Test Subscription",
            config={"export_path": "/exports"},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        factory.session.add(sub)
        await factory.session.commit()

        # Mock the ingestion manager
        import whatsapp_sync.ingestion.manager
        mock_manager = AsyncMock()
        mock_manager.run_subscription = AsyncMock(return_value=MagicMock(
            success=True,
            items_processed=10,
            items_created=5,
            items_updated=3,
            items_failed=0,
        ))
        whatsapp_sync.ingestion.manager.IngestionManager = MagicMock(return_value=mock_manager)

        response = await authenticated_client.post(f"/api/v1/ingestion/subscriptions/{sub.id}/run")
        assert response.status_code == 202
        data = response.json()
        assert "job_id" in data
        assert data["status"] == "started"

    @pytest.mark.asyncio
    async def test_list_ingestion_jobs(self, authenticated_client: AsyncClient, factory):
        """Test listing ingestion jobs"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Subscription",
            config={},
            selection_policy={},
            filters={},
        )
        factory.session.add(sub)
        await factory.session.commit()

        for i in range(5):
            job = IngestionJob(
                tenant_id=tenant.id,
                subscription_id=sub.id,
                connector_id=connector.id,
                triggered_by="schedule" if i % 2 == 0 else "manual",
                status=IngestionStatus.COMPLETED if i < 3 else IngestionStatus.FAILED,
                started_at=datetime.now(timezone.utc),
                completed_at=datetime.now(timezone.utc),
                total_items=100,
                successful_items=90,
                failed_items=10,
            )
            factory.session.add(job)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/ingestion/jobs")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 5

    @pytest.mark.asyncio
    async def test_get_ingestion_job(self, authenticated_client: AsyncClient, factory):
        """Test getting ingestion job by ID"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Subscription",
            config={},
            selection_policy={},
            filters={},
        )
        factory.session.add(sub)
        await factory.session.commit()

        job = IngestionJob(
            tenant_id=tenant.id,
            subscription_id=sub.id,
            connector_id=connector.id,
            triggered_by="manual",
            status=IngestionStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            total_items=50,
            processed_items=25,
        )
        factory.session.add(job)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/ingestion/jobs/{job.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(job.id)
        assert data["status"] == "running"
        assert data["processed_items"] == 25

    @pytest.mark.asyncio
    async def test_get_job_logs(self, authenticated_client: AsyncClient, factory):
        """Test getting ingestion job logs"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Subscription",
            config={},
            selection_policy={},
            filters={},
        )
        factory.session.add(sub)
        await factory.session.commit()

        job = IngestionJob(
            tenant_id=tenant.id,
            subscription_id=sub.id,
            connector_id=connector.id,
            triggered_by="manual",
            status=IngestionStatus.COMPLETED,
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            error_details={"logs": ["Started sync", "Processed 10 chats", "Completed"]},
        )
        factory.session.add(job)
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/ingestion/jobs/{job.id}/logs")
        assert response.status_code == 200
        data = response.json()
        assert "logs" in data
        assert "Started sync" in data["logs"]


class TestConnectorHealthCheck:
    """Test connector health checks"""

    @pytest.mark.asyncio
    async def test_connector_health_check(self, authenticated_client: AsyncClient, factory):
        """Test running connector health check"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats"],
            config_schema={},
            default_config={},
            health_check_url="http://localhost:8000/health",
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        # Mock the connector's test_connection
        import whatsapp_sync.ingestion.whatsapp_export
        mock_connector = AsyncMock(spec=WhatsAppExportConnector)
        mock_connector.test_connection = AsyncMock(return_value=MagicMock(
            success=True,
            items_processed=1,
            metadata={"export_files": ["test_chat.txt"]},
        ))
        whatsapp_sync.ingestion.whatsapp_export.WhatsAppExportConnector = MagicMock(return_value=mock_connector)

        response = await authenticated_client.post(f"/api/v1/ingestion/connectors/{connector.id}/health-check")
        assert response.status_code == 200
        data = response.json()
        assert data["healthy"] is True
        assert "last_health_check" in data


class TestIngestionRBAC:
    """Test RBAC on ingestion endpoints"""

    @pytest.mark.asyncio
    async def test_ingestion_read_permission(self, async_client: AsyncClient, factory):
        """Test ingestion:read permission"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")  # No ingestion:read
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/ingestion/connectors")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_ingestion_run_permission(self, async_client: AsyncClient, factory):
        """Test ingestion:run permission"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No ingestion:run
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Sub",
            config={},
            selection_policy={},
            filters={},
        )
        factory.session.add_all([connector, sub])
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(f"/api/v1/ingestion/subscriptions/{sub.id}/run")
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_ingestion_config_permission(self, async_client: AsyncClient, factory):
        """Test ingestion:config permission for creating connectors"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="tenant_admin")  # Has ingestion:config
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.post(
            "/api/v1/ingestion/connectors",
            json={
                "name": "New Connector",
                "connector_type": "whatsapp_export",
                "capabilities": [],
                "config_schema": {},
                "default_config": {},
            },
        )
        assert response.status_code == 201


class TestIngestionValidation:
    """Test ingestion validation"""

    @pytest.mark.asyncio
    async def test_create_subscription_invalid_cron(self, authenticated_client: AsyncClient, factory):
        """Test creating subscription with invalid cron"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        await factory.session.commit()

        response = await authenticated_client.post(
            "/api/v1/ingestion/subscriptions",
            json={
                "connector_id": str(connector.id),
                "name": "Test",
                "config": {},
                "schedule_cron": "invalid cron",
            },
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_subscription_nonexistent_connector(self, authenticated_client: AsyncClient):
        """Test creating subscription with non-existent connector"""
        fake_connector_id = uuid.uuid4()
        response = await authenticated_client.post(
            "/api/v1/ingestion/subscriptions",
            json={
                "connector_id": str(fake_connector_id),
                "name": "Test",
                "config": {},
            },
        )
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_run_subscription_not_active(self, authenticated_client: AsyncClient, factory):
        """Test running paused subscription"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        factory.session.add(connector)
        sub = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Paused Sub",
            config={},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.PAUSED,
        )
        factory.session.add_all([connector, sub])
        await factory.session.commit()

        response = await authenticated_client.post(f"/api/v1/ingestion/subscriptions/{sub.id}/run")
        assert response.status_code == 400
        assert "not active" in response.json()["detail"].lower()
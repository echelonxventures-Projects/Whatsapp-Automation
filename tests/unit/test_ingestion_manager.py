"""
Unit tests for Ingestion Manager.
Tests upsert logic, deduplication, and pipeline orchestration.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import (
    Chat,
    ChatParticipant,
    Contact,
    ContactType,
    Connector,
    ConnectorType,
    IngestionJob,
    IngestionStatus,
    Media,
    Message,
    MessageDirection,
    MessageType,
    Subscription,
    SubscriptionStatus,
    Tenant,
)
from whatsapp_sync.ingestion.base import ConnectorResult, ParsedContact, ParsedChat, ParsedMessage, ParsedMedia
from whatsapp_sync.ingestion.manager import IngestionManager
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector


class TestIngestionManager:
    """Test IngestionManager class"""

    @pytest.fixture
    def ingestion_manager(self, db_session, test_settings: TestSettings, factory):
        """Create ingestion manager with test tenant"""
        async def _create():
            tenant = await factory.create_tenant()
            await db_session.commit()
            manager = IngestionManager(tenant.id, test_settings)
            manager.db._engine = db_session.bind
            manager.db._session_factory = lambda: db_session
            return manager, tenant

        return _create

    @pytest.fixture
    def mock_connector(self):
        """Create mock connector"""
        connector = AsyncMock(spec=WhatsAppExportConnector)
        connector.initialize = AsyncMock()
        connector.discover_sources = AsyncMock()
        connector.fetch_messages = AsyncMock()
        return connector

    @pytest.mark.asyncio
    async def test_get_connector(self, ingestion_manager):
        """Test getting connector instance"""
        manager, tenant = await ingestion_manager()

        config = {"export_path": "/exports", "media_path": "/media"}
        connector = manager.get_connector("whatsapp_export", config)

        assert isinstance(connector, WhatsAppExportConnector)
        assert connector.export_path.name == "exports"

    @pytest.mark.asyncio
    async def test_get_connector_cached(self, ingestion_manager):
        """Test connector caching"""
        manager, tenant = await ingestion_manager()

        config = {"export_path": "/exports", "media_path": "/media"}
        connector1 = manager.get_connector("whatsapp_export", config)
        connector2 = manager.get_connector("whatsapp_export", config)

        assert connector1 is connector2

    @pytest.mark.asyncio
    async def test_get_connector_unknown_type(self, ingestion_manager):
        """Test unknown connector type raises error"""
        manager, tenant = await ingestion_manager()

        with pytest.raises(ValueError, match="Unknown connector type"):
            manager.get_connector("unknown_type", {})

    @pytest.mark.asyncio
    async def test_run_subscription_success(self, ingestion_manager, mock_connector):
        """Test successful subscription run"""
        manager, tenant = await ingestion_manager()

        # Create subscription
        connector_model = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        manager.db._session_factory().add(connector_model)
        await manager.db._session_factory().commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector_model.id,
            name="Test Subscription",
            config={"export_path": "/exports"},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        manager.db._session_factory().add(subscription)
        await manager.db._session_factory().commit()

        # Mock connector methods
        mock_connector.discover_sources.return_value = AsyncMock()
        mock_connector.fetch_messages.return_value = AsyncMock()

        with patch.object(manager, 'get_connector', return_value=mock_connector):
            with patch.object(manager, '_execute_ingestion') as mock_execute:
                mock_execute.return_value = ConnectorResult(
                    success=True,
                    items_processed=10,
                    items_created=5,
                    items_updated=3,
                    items_failed=0,
                )

                result = await manager.run_subscription(subscription)

                assert result.success is True
                assert result.items_processed == 10

                # Check job was created and updated
                from whatsapp_sync.domain.models import IngestionJob
                stmt = select(IngestionJob).where(IngestionJob.subscription_id == subscription.id)
                result = await manager.db._session_factory().execute(stmt)
                job = result.scalar_one()
                assert job.status == IngestionStatus.COMPLETED
                assert job.successful_items == 8
                assert job.failed_items == 0

    @pytest.mark.asyncio
    async def test_run_subscription_failure(self, ingestion_manager, mock_connector):
        """Test failed subscription run"""
        manager, tenant = await ingestion_manager()

        connector_model = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        manager.db._session_factory().add(connector_model)
        await manager.db._session_factory().commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector_model.id,
            name="Test Subscription",
            config={"export_path": "/exports"},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
            max_consecutive_failures=3,
        )
        manager.db._session_factory().add(subscription)
        await manager.db._session_factory().commit()

        with patch.object(manager, 'get_connector', return_value=mock_connector):
            with patch.object(manager, '_execute_ingestion') as mock_execute:
                mock_execute.return_value = ConnectorResult(
                    success=False,
                    error_message="Connection failed",
                    items_failed=1,
                )

                result = await manager.run_subscription(subscription)

                assert result.success is False
                assert result.error_message == "Connection failed"

                # Check job status
                from whatsapp_sync.domain.models import IngestionJob
                stmt = select(IngestionJob).where(IngestionJob.subscription_id == subscription.id)
                result = await manager.db._session_factory().execute(stmt)
                job = result.scalar_one()
                assert job.status == IngestionStatus.FAILED
                assert job.failed_items == 1

    @pytest.mark.asyncio
    async def test_run_subscription_exception(self, ingestion_manager, mock_connector):
        """Test subscription run with exception"""
        manager, tenant = await ingestion_manager()

        connector_model = Connector(
            tenant_id=tenant.id,
            name="Test Connector",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        manager.db._session_factory().add(connector_model)
        await manager.db._session_factory().commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector_model.id,
            name="Test Subscription",
            config={},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        manager.db._session_factory().add(subscription)
        await manager.db._session_factory().commit()

        with patch.object(manager, 'get_connector', return_value=mock_connector):
            with patch.object(manager, '_execute_ingestion', side_effect=Exception("Unexpected error")):
                result = await manager.run_subscription(subscription)

                assert result.success is False
                assert "Unexpected error" in result.error_message

    @pytest.mark.asyncio
    async def test_upsert_contact_create(self, ingestion_manager, db_session, factory):
        """Test upserting new contact"""
        manager, tenant = await ingestion_manager()

        parsed = ParsedContact(
            wa_id="5551234567@c.us",
            name="John Doe",
            push_name="John",
            phone_normalized="+15551234567",
            phone_raw="(555) 123-4567",
            contact_type=ContactType.INDIVIDUAL.value,
            profile_pic_url="https://example.com/photo.jpg",
            about="Hey there!",
            is_business=False,
            source_data={"source": "test"},
        )

        async with manager.db.session() as session:
            contact = await manager._upsert_contact(session, parsed)

        assert contact.id is not None
        assert contact.wa_id == "5551234567@c.us"
        assert contact.name == "John Doe"
        assert contact.push_name == "John"

    @pytest.mark.asyncio
    async def test_upsert_contact_update(self, ingestion_manager, db_session, factory):
        """Test updating existing contact"""
        manager, tenant = await ingestion_manager()

        # Create existing contact
        existing = Contact(
            tenant_id=tenant.id,
            wa_id="5551234567@c.us",
            name="Old Name",
            push_name="Old",
            phone_normalized="+15551234567",
            contact_type=ContactType.INDIVIDUAL,
            source="test",
            source_data={},
        )
        async with manager.db.session() as session:
            session.add(existing)
            await session.commit()
            await session.refresh(existing)

        # Upsert with new data
        parsed = ParsedContact(
            wa_id="5551234567@c.us",
            name="New Name",
            push_name="New",
            phone_normalized="+15551234567",
            phone_raw="(555) 123-4567",
            contact_type=ContactType.INDIVIDUAL.value,
            profile_pic_url="https://example.com/new.jpg",
            about="Updated bio",
            is_business=True,
            source_data={"updated": True},
        )

        async with manager.db.session() as session:
            contact = await manager._upsert_contact(session, parsed)

        assert contact.id == existing.id
        assert contact.name == "New Name"
        assert contact.push_name == "New"
        assert contact.profile_pic_url == "https://example.com/new.jpg"
        assert contact.about == "Updated bio"
        assert contact.is_business is True
        assert contact.source_data["updated"] is True
        # Original fields preserved
        assert contact.phone_normalized == "+15551234567"

    @pytest.mark.asyncio
    async def test_upsert_chat_create(self, ingestion_manager, db_session, factory):
        """Test upserting new chat"""
        manager, tenant = await ingestion_manager()

        # Create participants
        contact1 = Contact(tenant_id=tenant.id, wa_id="1@c.us", source="test")
        contact2 = Contact(tenant_id=tenant.id, wa_id="2@c.us", source="test")
        async with manager.db.session() as session:
            session.add_all([contact1, contact2])
            await session.commit()

        contact_map = {"1@c.us": contact1, "2@c.us": contact2}

        parsed = ParsedChat(
            wa_id="group123@g.us",
            name="Test Group",
            chat_type=ContactType.GROUP.value,
            participants=[
                ParsedContact(wa_id="1@c.us", name="Alice"),
                ParsedContact(wa_id="2@c.us", name="Bob"),
            ],
            description="A test group",
            profile_pic_url="https://example.com/group.jpg",
            is_archived=False,
            is_pinned=True,
            source_data={"source": "test"},
        )

        async with manager.db.session() as session:
            chat = await manager._upsert_chat(session, parsed, contact_map)

        assert chat.id is not None
        assert chat.wa_id == "group123@g.us"
        assert chat.name == "Test Group"
        assert chat.chat_type == ContactType.GROUP

        # Check participants
        stmt = select(ChatParticipant).where(ChatParticipant.chat_id == chat.id)
        result = await session.execute(stmt)
        participants = result.scalars().all()
        assert len(participants) == 2

    @pytest.mark.asyncio
    async def test_upsert_chat_update(self, ingestion_manager, db_session, factory):
        """Test updating existing chat"""
        manager, tenant = await ingestion_manager()

        # Create existing chat
        existing = Chat(
            tenant_id=tenant.id,
            wa_id="group123@g.us",
            name="Old Group Name",
            chat_type=ContactType.GROUP,
            is_archived=False,
            is_pinned=False,
            source="test",
            source_data={},
        )
        async with manager.db.session() as session:
            session.add(existing)
            await session.commit()
            await session.refresh(existing)

        # Create contacts for participants
        contact1 = Contact(tenant_id=tenant.id, wa_id="1@c.us", source="test")
        contact2 = Contact(tenant_id=tenant.id, wa_id="2@c.us", source="test")
        async with manager.db.session() as session:
            session.add_all([contact1, contact2])
            await session.commit()

        contact_map = {"1@c.us": contact1, "2@c.us": contact2}

        parsed = ParsedChat(
            wa_id="group123@g.us",
            name="New Group Name",
            chat_type=ContactType.GROUP.value,
            participants=[
                ParsedContact(wa_id="1@c.us", name="Alice"),
                ParsedContact(wa_id="2@c.us", name="Bob"),
            ],
            description="Updated description",
            profile_pic_url="https://example.com/new_group.jpg",
            is_archived=True,
            is_pinned=True,
            source_data={"updated": True},
        )

        async with manager.db.session() as session:
            chat = await manager._upsert_chat(session, parsed, contact_map)

        assert chat.id == existing.id
        assert chat.name == "New Group Name"
        assert chat.description == "Updated description"
        assert chat.profile_pic_url == "https://example.com/new_group.jpg"
        assert chat.is_archived is True
        assert chat.is_pinned is True
        assert chat.source_data["updated"] is True

    @pytest.mark.asyncio
    async def test_process_message_create(self, ingestion_manager, db_session, factory):
        """Test processing new message"""
        manager, tenant = await ingestion_manager()

        # Setup chat and sender
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        contact_map = {contact.wa_id: contact}

        parsed_message = ParsedMessage(
            wa_message_id="msg123",
            wa_chat_id=chat.wa_id,
            wa_sender_id=contact.wa_id,
            text="Hello world",
            message_type=MessageType.TEXT.value,
            direction=MessageDirection.INBOUND.value,
            timestamp=datetime.now(timezone.utc),
            is_from_me=False,
            structured_content={},
            reactions=[],
            is_forwarded=False,
            is_starred=False,
            is_system=False,
            source_data={"line_number": 1},
        )

        async with manager.db.session() as session:
            is_new = await manager._process_message(session, chat, parsed_message, None, contact_map)

        assert is_new is True

        # Verify message was created
        stmt = select(Message).where(Message.wa_message_id == "msg123")
        result = await session.execute(stmt)
        message = result.scalar_one()
        assert message.text == "Hello world"
        assert message.chat_id == chat.id
        assert message.sender_id == contact.id

    @pytest.mark.asyncio
    async def test_process_message_update(self, ingestion_manager, db_session, factory):
        """Test updating existing message"""
        manager, tenant = await ingestion_manager()

        # Setup
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        # Create existing message
        existing = Message(
            tenant_id=tenant.id,
            chat_id=chat.id,
            sender_id=contact.id,
            wa_message_id="msg123",
            wa_chat_id=chat.wa_id,
            wa_sender_id=contact.wa_id,
            text="Original text",
            message_type=MessageType.TEXT,
            direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
            source="test",
            source_data={},
        )
        async with manager.db.session() as session:
            session.add(existing)
            await session.commit()
            await session.refresh(existing)

        contact_map = {contact.wa_id: contact}

        parsed_message = ParsedMessage(
            wa_message_id="msg123",
            wa_chat_id=chat.wa_id,
            wa_sender_id=contact.wa_id,
            text="Updated text",
            message_type=MessageType.TEXT.value,
            direction=MessageDirection.INBOUND.value,
            timestamp=datetime.now(timezone.utc),
            is_from_me=False,
            structured_content={"edited": True},
            reactions=[{"emoji": "👍", "count": 1}],
            is_forwarded=False,
            is_starred=True,
            is_system=False,
            edited_at=datetime.now(timezone.utc),
            source_data={"line_number": 1},
        )

        async with manager.db.session() as session:
            is_new = await manager._process_message(session, chat, parsed_message, None, contact_map)

        assert is_new is False

        # Verify message was updated
        await session.refresh(existing)
        assert existing.text == "Updated text"
        assert existing.structured_content == {"edited": True}
        assert existing.reactions == [{"emoji": "👍", "count": 1}]
        assert existing.is_starred is True
        assert existing.edited_at is not None

    @pytest.mark.asyncio
    async def test_process_message_with_media(self, ingestion_manager, db_session, factory):
        """Test processing message with media"""
        manager, tenant = await ingestion_manager()

        # Setup
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        contact_map = {contact.wa_id: contact}

        parsed_media = ParsedMedia(
            wa_media_id="media123",
            filename="photo.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE.value,
            file_size=1024,
            sha256_hash="abc123",
            file_path="/tmp/photo.jpg",
        )

        parsed_message = ParsedMessage(
            wa_message_id="msg123",
            wa_chat_id=chat.wa_id,
            wa_sender_id=contact.wa_id,
            text=None,
            message_type=MessageType.IMAGE.value,
            direction=MessageDirection.INBOUND.value,
            timestamp=datetime.now(timezone.utc),
            is_from_me=False,
            structured_content={"filename": "photo.jpg"},
            source_data={},
        )

        # Mock object storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        manager.object_storage = mock_storage

        async with manager.db.session() as session:
            is_new = await manager._process_message(session, chat, parsed_message, parsed_media, contact_map)

        assert is_new is True

        # Verify media was created and linked
        stmt = select(Media).where(Media.sha256_hash == "abc123")
        result = await session.execute(stmt)
        media = result.scalar_one()
        assert media is not None
        assert media.filename == "photo.jpg"
        assert media.storage_path == "key"

        # Verify message links to media
        stmt = select(Message).where(Message.wa_message_id == "msg123")
        result = await session.execute(stmt)
        message = result.scalar_one()
        assert message.media_id == media.id

    @pytest.mark.asyncio
    async def test_upsert_media_deduplication(self, ingestion_manager, db_session, factory):
        """Test media deduplication by hash"""
        manager, tenant = await ingestion_manager()

        parsed_media = ParsedMedia(
            wa_media_id="media123",
            filename="photo.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE.value,
            file_size=1024,
            sha256_hash="samehash123",
            file_path="/tmp/photo.jpg",
        )

        # First upsert
        async with manager.db.session() as session:
            media1 = await manager._upsert_media(session, parsed_media)

        # Second upsert with same hash
        parsed_media2 = ParsedMedia(
            wa_media_id="media456",
            filename="photo_copy.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE.value,
            file_size=1024,
            sha256_hash="samehash123",
            file_path="/tmp/photo_copy.jpg",
        )

        async with manager.db.session() as session:
            media2 = await manager._upsert_media(session, parsed_media2)

        # Should return same media record
        assert media1.id == media2.id
        assert media1.wa_media_id == "media123"  # First one preserved

    @pytest.mark.asyncio
    async def test_selection_policy_filter(self, ingestion_manager):
        """Test selection policy filtering"""
        manager, tenant = await ingestion_manager()

        # Chat that matches policy
        chat1 = ParsedChat(
            wa_id="match@c.us",
            name="Match Chat",
            chat_type=ContactType.INDIVIDUAL.value,
            participants=[],
        )

        # Chat that doesn't match
        chat2 = ParsedChat(
            wa_id="nomatch@c.us",
            name="No Match Chat",
            chat_type=ContactType.INDIVIDUAL.value,
            participants=[],
        )

        policy = {"include_chats": ["Match Chat"]}
        filters = {}

        assert manager._matches_selection_policy(chat1, policy, filters) is True
        assert manager._matches_selection_policy(chat2, policy, filters) is False


class TestConnectorResult:
    """Test ConnectorResult dataclass"""

    def test_connector_result_success(self):
        """Test successful result"""
        from whatsapp_sync.ingestion.base import ConnectorResult
        result = ConnectorResult(
            success=True,
            items_processed=100,
            items_created=50,
            items_updated=30,
            items_failed=0,
        )
        assert result.success is True
        assert result.items_processed == 100

    def test_connector_result_failure(self):
        """Test failed result"""
        from whatsapp_sync.ingestion.base import ConnectorResult
        result = ConnectorResult(
            success=False,
            error_message="Connection timeout",
            error_details={"code": "TIMEOUT"},
            items_failed=5,
        )
        assert result.success is False
        assert result.error_message == "Connection timeout"
        assert result.error_details["code"] == "TIMEOUT"
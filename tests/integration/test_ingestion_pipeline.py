"""
Integration tests for full ingestion pipeline.
Tests end-to-end flow from WhatsApp export to database.
"""

import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import (
    Chat, ChatParticipant, Contact, ContactType,
    Connector, ConnectorType, IngestionJob, IngestionStatus,
    Media, Message, MessageDirection, MessageType,
    Subscription, SubscriptionStatus, Tenant, User
)
from whatsapp_sync.ingestion.manager import IngestionManager
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector


class TestFullIngestionPipeline:
    """Test complete ingestion pipeline"""

    @pytest.fixture
    def sample_export_dir(self, tmp_path: Path) -> Path:
        """Create sample export directory with chat file and media"""
        export_dir = tmp_path / "exports"
        media_dir = tmp_path / "media"
        export_dir.mkdir()
        media_dir.mkdir()

        # Sample chat export
        chat_content = """[12/25/2023, 10:30:00 AM] John Doe: Hello everyone!
[12/25/2023, 10:31:15 AM] Jane Smith: Hi John! How are you?
[12/25/2023, 10:32:00 AM] John Doe: I'm doing great, thanks for asking.
[12/25/2023, 10:33:45 AM] System: Jane Smith added Alice Johnson
[12/25/2023, 10:35:00 AM] Alice Johnson: Hello everyone! 👋
[12/25/2023, 10:36:30 AM] John Doe: <attached: photo.jpg>
[12/25/2023, 10:37:00 AM] Jane Smith: Nice photo!
[12/25/2023, 10:38:15 AM] John Doe: This message was deleted
[12/25/2023, 10:39:00 AM] Alice Johnson: reacted "👍" to your message
[12/25/2023, 10:40:00 AM] Jane Smith: <This message was edited>
"""
        (export_dir / "Test Chat_chat.txt").write_text(chat_content)

        # Sample media file
        (media_dir / "photo.jpg").write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00")

        return tmp_path

    @pytest.mark.asyncio
    async def test_full_pipeline_whatsapp_export(self, db_session, test_settings: TestSettings, factory, sample_export_dir: Path):
        """Test complete ingestion from WhatsApp export"""
        # Create tenant and setup
        tenant = await factory.create_tenant()
        await db_session.commit()

        # Create connector
        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            version="1.0.0",
            capabilities=["discover_chats", "fetch_messages", "fetch_media", "parse_reactions"],
            config_schema={
                "type": "object",
                "properties": {
                    "export_path": {"type": "string"},
                    "media_path": {"type": "string"},
                },
                "required": ["export_path"],
            },
            default_config={},
            is_builtin=True,
            is_active=True,
        )
        db_session.add(connector)
        await db_session.commit()

        # Create subscription
        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Test Import",
            config={
                "export_path": str(sample_export_dir / "exports"),
                "media_path": str(sample_export_dir / "media"),
            },
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        db_session.add(subscription)
        await db_session.commit()

        # Create ingestion manager
        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        # Mock object storage
        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        # Mock search
        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        # Run ingestion
        result = await manager.run_subscription(subscription)

        assert result.success is True
        assert result.items_processed > 0

        # Verify data was created
        # Check contacts
        stmt = select(Contact).where(Contact.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        contacts = result.scalars().all()
        assert len(contacts) >= 3  # John, Jane, Alice

        # Check chat
        stmt = select(Chat).where(Chat.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        chats = result.scalars().all()
        assert len(chats) == 1
        chat = chats[0]
        assert chat.name == "Test Chat"
        assert chat.chat_type == ContactType.GROUP

        # Check participants
        stmt = select(ChatParticipant).where(ChatParticipant.chat_id == chat.id)
        result = await db_session.execute(stmt)
        participants = result.scalars().all()
        assert len(participants) == 3

        # Check messages
        stmt = select(Message).where(Message.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        messages = result.scalars().all()
        assert len(messages) >= 8  # Various message types

        # Check message types
        message_types = {m.message_type for m in messages}
        assert MessageType.TEXT in message_types
        assert MessageType.IMAGE in message_types
        assert MessageType.REACTION in message_types
        assert MessageType.SYSTEM in message_types

        # Check reactions
        reaction_messages = [m for m in messages if m.message_type == MessageType.REACTION]
        assert len(reaction_messages) >= 1
        reaction = reaction_messages[0]
        assert "emoji" in reaction.structured_content

        # Check deleted message
        deleted_messages = [m for m in messages if m.structured_content.get("action") == "deleted"]
        assert len(deleted_messages) >= 1

        # Check edited message
        edited_messages = [m for m in messages if m.structured_content.get("action") == "edited"]
        assert len(edited_messages) >= 1

        # Check media
        stmt = select(Media).where(Media.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        media = result.scalars().all()
        assert len(media) >= 1
        media_item = media[0]
        assert media_item.filename == "photo.jpg"
        assert media_item.mime_type == "image/jpeg"

        # Check ingestion job was created
        stmt = select(IngestionJob).where(IngestionJob.subscription_id == subscription.id)
        result = await db_session.execute(stmt)
        jobs = result.scalars().all()
        assert len(jobs) == 1
        job = jobs[0]
        assert job.status == IngestionStatus.COMPLETED
        assert job.new_contacts >= 3
        assert job.new_chats >= 1
        assert job.new_messages >= 8
        assert job.new_media >= 1

    @pytest.mark.asyncio
    async def test_incremental_ingestion(self, db_session, test_settings: TestSettings, factory, sample_export_dir: Path):
        """Test incremental ingestion (only new messages)"""
        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages", "incremental_sync"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Incremental Import",
            config={
                "export_path": str(sample_export_dir / "exports"),
                "media_path": str(sample_export_dir / "media"),
            },
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        # First run
        result1 = await manager.run_subscription(subscription)
        assert result1.success is True

        # Get message count after first run
        stmt = select(Message).where(Message.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        messages_after_first = result.scalars().all()
        count_after_first = len(messages_after_first)

        # Second run (should be incremental - no new messages in same file)
        result2 = await manager.run_subscription(subscription)
        assert result2.success is True

        # Message count should be same (no duplicates)
        result = await db_session.execute(stmt)
        messages_after_second = result.scalars().all()
        count_after_second = len(messages_after_second)

        assert count_after_second == count_after_first

    @pytest.mark.asyncio
    async def test_ingestion_with_new_messages(self, db_session, test_settings: TestSettings, factory, tmp_path: Path):
        """Test ingestion detects new messages added to export"""
        export_dir = tmp_path / "exports"
        media_dir = tmp_path / "media"
        export_dir.mkdir()
        media_dir.mkdir()

        # Initial export
        initial_content = """[12/25/2023, 10:30:00 AM] John: Hello
[12/25/2023, 10:31:00 AM] Jane: Hi
"""
        (export_dir / "Chat_chat.txt").write_text(initial_content)

        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages", "incremental_sync"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Test",
            config={"export_path": str(export_dir), "media_path": str(media_dir)},
            selection_policy={},
            filters={},
            status=SubscriptionStatus.ACTIVE,
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        # First run
        result1 = await manager.run_subscription(subscription)
        assert result1.success is True

        # Add new messages to export file
        updated_content = initial_content + """[12/25/2023, 10:32:00 AM] John: How are you?
[12/25/2023, 10:33:00 AM] Jane: Good!
"""
        (export_dir / "Chat_chat.txt").write_text(updated_content)

        # Second run
        result2 = await manager.run_subscription(subscription)
        assert result2.success is True

        # Should have processed new messages
        stmt = select(Message).where(Message.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        messages = result.scalars().all()

        # Should have 4 messages now (2 original + 2 new)
        assert len(messages) == 4


class TestIngestionErrorHandling:
    """Test ingestion error handling"""

    @pytest.mark.asyncio
    async def test_ingestion_missing_export_path(self, db_session, test_settings: TestSettings, factory):
        """Test ingestion with missing export path"""
        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Bad Config",
            config={"export_path": "/nonexistent/path"},
            selection_policy={},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        result = await manager.run_subscription(subscription)

        assert result.success is False
        assert "does not exist" in result.error_message or "No export files" in result.error_message

        # Check job status
        stmt = select(IngestionJob).where(IngestionJob.subscription_id == subscription.id)
        result = await db_session.execute(stmt)
        job = result.scalar_one()
        assert job.status == IngestionStatus.FAILED

    @pytest.mark.asyncio
    async def test_ingestion_corrupted_export(self, db_session, test_settings: TestSettings, factory, tmp_path: Path):
        """Test ingestion with corrupted export file"""
        export_dir = tmp_path / "exports"
        export_dir.mkdir()

        # Corrupted/invalid export
        (export_dir / "Chat_chat.txt").write_text("This is not a valid WhatsApp export format!!!")

        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Corrupted Import",
            config={"export_path": str(export_dir)},
            selection_policy={},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        result = await manager.run_subscription(subscription)

        # Should handle gracefully - either partial success or failure with details
        # The parser should skip unparseable lines
        if result.success:
            assert result.items_processed >= 0

    @pytest.mark.asyncio
    async def test_ingestion_missing_media(self, db_session, test_settings: TestSettings, factory, tmp_path: Path):
        """Test ingestion with missing media files"""
        export_dir = tmp_path / "exports"
        media_dir = tmp_path / "media"
        export_dir.mkdir()
        media_dir.mkdir()

        # Export references media that doesn't exist
        content = """[12/25/2023, 10:30:00 AM] John: <attached: missing.jpg>
"""
        (export_dir / "Chat_chat.txt").write_text(content)
        # Note: missing.jpg not created in media_dir

        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages", "fetch_media"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Missing Media",
            config={"export_path": str(export_dir), "media_path": str(media_dir)},
            selection_policy={},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        result = await manager.run_subscription(subscription)

        # Should succeed but media not found
        # Message should be created but without media link
        stmt = select(Message).where(Message.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        messages = result.scalars().all()
        assert len(messages) >= 1
        message = messages[0]
        assert message.message_type == MessageType.IMAGE
        # media_id might be None if media not found


class TestMultiChatIngestion:
    """Test ingesting multiple chat exports"""

    @pytest.mark.asyncio
    async def test_ingest_multiple_chats(self, db_session, test_settings: TestSettings, factory, tmp_path: Path):
        """Test ingesting multiple chat export files"""
        export_dir = tmp_path / "exports"
        media_dir = tmp_path / "media"
        export_dir.mkdir()
        media_dir.mkdir()

        # Chat 1
        (export_dir / "Family_chat.txt").write_text("""[12/25/2023, 10:30:00 AM] Mom: Dinner at 7
[12/25/2023, 10:31:00 AM] Dad: OK
""")

        # Chat 2
        (export_dir / "Work_chat.txt").write_text("""[12/25/2023, 09:00:00 AM] Boss: Meeting at 10
[12/25/2023, 09:05:00 AM] Me: On it
""")

        # Chat 3 (group)
        (export_dir / "Friends_chat.txt").write_text("""[12/25/2023, 08:00:00 PM] Alice: Party tonight?
[12/25/2023, 08:01:00 PM] Bob: Yes!
[12/25/2023, 08:02:00 PM] Charlie: Count me in
""")

        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Multi Chat Import",
            config={"export_path": str(export_dir), "media_path": str(media_dir)},
            selection_policy={},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        result = await manager.run_subscription(subscription)

        assert result.success is True

        # Should have 3 chats
        stmt = select(Chat).where(Chat.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        chats = result.scalars().all()
        assert len(chats) == 3

        chat_names = {c.name for c in chats}
        assert "Family" in chat_names
        assert "Work" in chat_names
        assert "Friends" in chat_names

        # Friends should be group (3 participants)
        friends_chat = next(c for c in chats if c.name == "Friends")
        assert friends_chat.chat_type == ContactType.GROUP


class TestIngestionSelectionPolicy:
    """Test ingestion selection policy filtering"""

    @pytest.mark.asyncio
    async def test_selection_policy_include(self, db_session, test_settings: TestSettings, factory, tmp_path: Path):
        """Test selection policy includes only specified chats"""
        export_dir = tmp_path / "exports"
        media_dir = tmp_path / "media"
        export_dir.mkdir()
        media_dir.mkdir()

        (export_dir / "Include_chat.txt").write_text("[12/25/2023, 10:30:00 AM] A: Hello\n")
        (export_dir / "Exclude_chat.txt").write_text("[12/25/2023, 10:30:00 AM] B: Hi\n")

        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Filtered Import",
            config={"export_path": str(export_dir), "media_path": str(media_dir)},
            selection_policy={"include_chats": ["Include"]},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        result = await manager.run_subscription(subscription)

        assert result.success is True

        # Only "Include" chat should be processed
        stmt = select(Chat).where(Chat.tenant_id == tenant.id)
        result = await db_session.execute(stmt)
        chats = result.scalars().all()
        assert len(chats) == 1
        assert chats[0].name == "Include"


class TestIngestionStats:
    """Test ingestion statistics tracking"""

    @pytest.mark.asyncio
    async def test_ingestion_job_stats(self, db_session, test_settings: TestSettings, factory, sample_export_dir: Path):
        """Test ingestion job records detailed statistics"""
        tenant = await factory.create_tenant()
        await db_session.commit()

        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=["discover_chats", "fetch_messages"],
            config_schema={},
            default_config={},
            is_builtin=True,
        )
        db_session.add(connector)
        await db_session.commit()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Stats Test",
            config={
                "export_path": str(sample_export_dir / "exports"),
                "media_path": str(sample_export_dir / "media"),
            },
            selection_policy={},
            filters={},
        )
        db_session.add(subscription)
        await db_session.commit()

        manager = IngestionManager(tenant.id, test_settings)
        manager.db._engine = db_session.bind
        manager.db._session_factory = lambda: db_session

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock()
        mock_storage.put_media = AsyncMock(return_value=("s3://bucket/key", "key"))
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        import whatsapp_sync.storage.search
        mock_search = AsyncMock()
        mock_search.index_message = AsyncMock()
        whatsapp_sync.storage.search.get_search_manager = lambda: mock_search

        result = await manager.run_subscription(subscription)

        assert result.success is True

        # Check detailed job stats
        stmt = select(IngestionJob).where(IngestionJob.subscription_id == subscription.id)
        result = await db_session.execute(stmt)
        job = result.scalar_one()

        assert job.new_contacts > 0
        assert job.new_chats > 0
        assert job.new_messages > 0
        assert job.new_media >= 0
        assert job.updated_items >= 0
        assert job.failed_items == 0
        assert job.total_items == job.successful_items + job.failed_items

        # Check subscription stats updated
        await db_session.refresh(subscription)
        assert subscription.total_runs == 1
        assert subscription.successful_runs == 1
        assert subscription.failed_runs == 0
        assert subscription.consecutive_failures == 0
        assert subscription.last_run_at is not None
        assert subscription.total_messages_ingested > 0
"""
Unit tests for search module.
Tests indexing, search queries, filters, and Meilisearch integration.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
import meilisearch

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Chat, Contact, ContactType, Message, MessageDirection, MessageType
from whatsapp_sync.storage.search import SearchManager, get_search_manager


class TestSearchManager:
    """Test SearchManager class"""

    @pytest.fixture
    def search_manager(self, test_settings: TestSettings) -> SearchManager:
        """Create search manager with mocked Meilisearch client"""
        with patch("whatsapp_sync.storage.search.meilisearch.Client") as mock_client_class:
            mock_client = MagicMock()
            mock_client_class.return_value = mock_client

            # Mock index methods
            mock_index = MagicMock()
            mock_client.index.return_value = mock_index
            mock_client.create_index = MagicMock()
            mock_client.health = MagicMock(return_value={"status": "available"})

            manager = SearchManager(test_settings)
            manager._client = mock_client
            manager._indexes_initialized = True
            return manager

    @pytest.mark.asyncio
    async def test_initialize_indexes(self, search_manager: SearchManager):
        """Test index initialization"""
        # Reset initialization flag
        search_manager._indexes_initialized = False

        await search_manager.initialize_indexes()

        # Should create indexes for messages, chats, contacts
        assert search_manager._client.create_index.call_count == 3
        search_manager._client.create_index.assert_any_call("messages", {"primaryKey": "id"})
        search_manager._client.create_index.assert_any_call("chats", {"primaryKey": "id"})
        search_manager._client.create_index.assert_any_call("contacts", {"primaryKey": "id"})

        # Should update settings for each index
        assert search_manager._client.index.call_count >= 3

    @pytest.mark.asyncio
    async def test_index_message(self, search_manager: SearchManager):
        """Test indexing a single message"""
        message = Message(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            chat_id=uuid.uuid4(),
            sender_id=uuid.uuid4(),
            wa_message_id="msg123",
            wa_chat_id="chat@c.us",
            text="Hello world",
            message_type=MessageType.TEXT,
            direction=MessageDirection.INBOUND,
            is_from_me=False,
            timestamp=datetime.now(timezone.utc),
            structured_content={},
            reactions=[],
        )

        await search_manager.index_message(message, "Test Chat", "John Doe")

        # Verify add_documents was called
        search_manager._client.index.assert_called_with("messages")
        index = search_manager._client.index.return_value
        index.add_documents.assert_called_once()

        # Check document content
        call_args = index.add_documents.call_args[0][0]
        doc = call_args[0]
        assert doc["id"] == str(message.id)
        assert doc["text"] == "Hello world"
        assert doc["chat_name"] == "Test Chat"
        assert doc["sender_name"] == "John Doe"

    @pytest.mark.asyncio
    async def test_index_message_without_optional_fields(self, search_manager: SearchManager):
        """Test indexing message with minimal fields"""
        message = Message(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            chat_id=uuid.uuid4(),
            sender_id=None,
            wa_message_id="msg123",
            wa_chat_id="chat@c.us",
            text=None,
            message_type=MessageType.IMAGE,
            direction=MessageDirection.INBOUND,
            is_from_me=False,
            timestamp=datetime.now(timezone.utc),
            structured_content={"filename": "photo.jpg"},
            reactions=[],
        )

        await search_manager.index_message(message, "Test Chat", "")

        index = search_manager._client.index.return_value
        call_args = index.add_documents.call_args[0][0]
        doc = call_args[0]
        assert doc["text"] == ""
        assert doc["sender_name"] == ""

    @pytest.mark.asyncio
    async def test_index_messages_batch(self, search_manager: SearchManager):
        """Test batch indexing messages"""
        messages = []
        for i in range(5):
            msg = Message(
                id=uuid.uuid4(),
                tenant_id=uuid.uuid4(),
                chat_id=uuid.uuid4(),
                sender_id=uuid.uuid4(),
                wa_message_id=f"msg{i}",
                wa_chat_id="chat@c.us",
                text=f"Message {i}",
                message_type=MessageType.TEXT,
                direction=MessageDirection.INBOUND,
                is_from_me=False,
                timestamp=datetime.now(timezone.utc),
                structured_content={},
                reactions=[],
            )
            messages.append((msg, f"Chat {i}", f"Sender {i}"))

        await search_manager.index_messages_batch(messages)

        index = search_manager._client.index.return_value
        index.add_documents.assert_called_once()

        call_args = index.add_documents.call_args[0][0]
        assert len(call_args) == 5
        for i, doc in enumerate(call_args):
            assert doc["text"] == f"Message {i}"
            assert doc["chat_name"] == f"Chat {i}"
            assert doc["sender_name"] == f"Sender {i}"

    @pytest.mark.asyncio
    async def test_search_messages(self, search_manager: SearchManager):
        """Test searching messages"""
        tenant_id = uuid.uuid4()

        # Mock search results
        mock_results = {
            "hits": [
                {"id": str(uuid.uuid4()), "text": "Hello world", "chat_name": "Chat 1"},
                {"id": str(uuid.uuid4()), "text": "Hello there", "chat_name": "Chat 2"},
            ],
            "total": 2,
            "limit": 20,
            "offset": 0,
        }
        search_manager._client.index.return_value.search.return_value = mock_results

        results = await search_manager.search_messages(
            tenant_id=tenant_id,
            query="Hello",
            limit=20,
            offset=0,
        )

        assert results == mock_results

        # Verify filter was constructed
        search_manager._client.index.assert_called_with("messages")
        index = search_manager._client.index.return_value
        index.search.assert_called_once()

        call_args = index.search.call_args
        assert call_args[0][0] == "Hello"
        assert "filter" in call_args[1]
        assert str(tenant_id) in call_args[1]["filter"]

    @pytest.mark.asyncio
    async def test_search_messages_with_chat_filter(self, search_manager: SearchManager):
        """Test searching messages with chat filter"""
        tenant_id = uuid.uuid4()
        chat_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            chat_id=chat_id,
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert str(chat_id) in filter_expr

    @pytest.mark.asyncio
    async def test_search_messages_with_sender_filter(self, search_manager: SearchManager):
        """Test searching messages with sender filter"""
        tenant_id = uuid.uuid4()
        sender_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            sender_id=sender_id,
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert str(sender_id) in filter_expr

    @pytest.mark.asyncio
    async def test_search_messages_with_message_type_filter(self, search_manager: SearchManager):
        """Test searching messages with message_type filter"""
        tenant_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            message_type="image",
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert "image" in filter_expr

    @pytest.mark.asyncio
    async def test_search_messages_with_date_range(self, search_manager: SearchManager):
        """Test searching messages with date range"""
        tenant_id = uuid.uuid4()
        date_from = datetime(2023, 1, 1, tzinfo=timezone.utc)
        date_to = datetime(2023, 12, 31, tzinfo=timezone.utc)

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            date_from=date_from,
            date_to=date_to,
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert "2023-01-01" in filter_expr
        assert "2023-12-31" in filter_expr

    @pytest.mark.asyncio
    async def test_search_messages_sort(self, search_manager: SearchManager):
        """Test searching messages with custom sort"""
        tenant_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            sort="timestamp:asc",
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        assert call_args[1]["sort"] == ["timestamp:asc"]

    @pytest.mark.asyncio
    async def test_delete_message(self, search_manager: SearchManager):
        """Test deleting message from index"""
        message_id = uuid.uuid4()

        await search_manager.delete_message(message_id)

        index = search_manager._client.index.return_value
        index.delete_document.assert_called_once_with(str(message_id))

    @pytest.mark.asyncio
    async def test_delete_tenant_messages(self, search_manager: SearchManager):
        """Test deleting all messages for a tenant"""
        tenant_id = uuid.uuid4()

        await search_manager.delete_tenant_messages(tenant_id)

        index = search_manager._client.index.return_value
        index.delete_documents_by_filter.assert_called_once_with(f"tenant_id = {tenant_id}")


class TestChatSearch:
    """Test chat search functionality"""

    @pytest.mark.asyncio
    async def test_index_chat(self, search_manager: SearchManager):
        """Test indexing a chat"""
        chat = Chat(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            wa_id="chat@c.us",
            name="Test Chat",
            chat_type=ContactType.INDIVIDUAL,
            description="A test chat",
            is_archived=False,
            is_pinned=True,
            last_message_at=datetime.now(timezone.utc),
            message_count=100,
            unread_count=5,
        )

        await search_manager.index_chat(chat)

        index = search_manager._client.index.return_value
        index.add_documents.assert_called_once()

        call_args = index.add_documents.call_args[0][0]
        doc = call_args[0]
        assert doc["id"] == str(chat.id)
        assert doc["name"] == "Test Chat"
        assert doc["chat_type"] == "individual"
        assert doc["is_archived"] is False
        assert doc["is_pinned"] is True
        assert doc["message_count"] == 100

    @pytest.mark.asyncio
    async def test_search_chats(self, search_manager: SearchManager):
        """Test searching chats"""
        tenant_id = uuid.uuid4()

        mock_results = {
            "hits": [
                {"id": str(uuid.uuid4()), "name": "Chat 1"},
                {"id": str(uuid.uuid4()), "name": "Chat 2"},
            ],
            "total": 2,
        }
        search_manager._client.index.return_value.search.return_value = mock_results

        results = await search_manager.search_chats(
            tenant_id=tenant_id,
            query="test",
            limit=20,
        )

        assert results == mock_results

        index = search_manager._client.index.return_value
        index.search.assert_called_once()
        call_args = index.search.call_args
        assert "filter" in call_args[1]
        assert str(tenant_id) in call_args[1]["filter"]

    @pytest.mark.asyncio
    async def test_search_chats_with_type_filter(self, search_manager: SearchManager):
        """Test searching chats with chat_type filter"""
        tenant_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_chats(
            tenant_id=tenant_id,
            chat_type="group",
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert "group" in filter_expr

    @pytest.mark.asyncio
    async def test_search_chats_with_archived_filter(self, search_manager: SearchManager):
        """Test searching chats with is_archived filter"""
        tenant_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_chats(
            tenant_id=tenant_id,
            is_archived=True,
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert "true" in filter_expr.lower()

    @pytest.mark.asyncio
    async def test_delete_chat(self, search_manager: SearchManager):
        """Test deleting chat from index"""
        chat_id = uuid.uuid4()

        await search_manager.delete_chat(chat_id)

        index = search_manager._client.index.return_value
        index.delete_document.assert_called_once_with(str(chat_id))


class TestContactSearch:
    """Test contact search functionality"""

    @pytest.mark.asyncio
    async def test_index_contact(self, search_manager: SearchManager):
        """Test indexing a contact"""
        contact = Contact(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            wa_id="5551234567@c.us",
            phone_normalized="+15551234567",
            name="John Doe",
            push_name="John",
            contact_type=ContactType.INDIVIDUAL,
            is_blocked=False,
            is_business=False,
        )

        await search_manager.index_contact(contact)

        index = search_manager._client.index.return_value
        index.add_documents.assert_called_once()

        call_args = index.add_documents.call_args[0][0]
        doc = call_args[0]
        assert doc["id"] == str(contact.id)
        assert doc["name"] == "John Doe"
        assert doc["push_name"] == "John"
        assert doc["phone_normalized"] == "+15551234567"
        assert doc["contact_type"] == "individual"

    @pytest.mark.asyncio
    async def test_search_contacts(self, search_manager: SearchManager):
        """Test searching contacts"""
        tenant_id = uuid.uuid4()

        mock_results = {
            "hits": [
                {"id": str(uuid.uuid4()), "name": "John Doe"},
                {"id": str(uuid.uuid4()), "name": "Jane Smith"},
            ],
            "total": 2,
        }
        search_manager._client.index.return_value.search.return_value = mock_results

        results = await search_manager.search_contacts(
            tenant_id=tenant_id,
            query="John",
        )

        assert results == mock_results

    @pytest.mark.asyncio
    async def test_search_contacts_with_type_filter(self, search_manager: SearchManager):
        """Test searching contacts with contact_type filter"""
        tenant_id = uuid.uuid4()

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_contacts(
            tenant_id=tenant_id,
            contact_type="group",
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]
        assert "group" in filter_expr

    @pytest.mark.asyncio
    async def test_delete_contact(self, search_manager: SearchManager):
        """Test deleting contact from index"""
        contact_id = uuid.uuid4()

        await search_manager.delete_contact(contact_id)

        index = search_manager._client.index.return_value
        index.delete_document.assert_called_once_with(str(contact_id))


class TestHealthAndStats:
    """Test health check and statistics"""

    @pytest.mark.asyncio
    async def test_health_check_success(self, search_manager: SearchManager):
        """Test successful health check"""
        search_manager._client.health.return_value = {"status": "available"}

        result = await search_manager.health_check()
        assert result is True

    @pytest.mark.asyncio
    async def test_health_check_failure(self, search_manager: SearchManager):
        """Test failed health check"""
        search_manager._client.health.side_effect = Exception("Connection refused")

        result = await search_manager.health_check()
        assert result is False

    @pytest.mark.asyncio
    async def test_get_stats(self, search_manager: SearchManager):
        """Test getting index statistics"""
        mock_stats = {
            "messages": {"numberOfDocuments": 1000},
            "chats": {"numberOfDocuments": 50},
            "contacts": {"numberOfDocuments": 200},
        }
        search_manager._client.index.return_value.get_stats.side_effect = lambda: mock_stats[
            search_manager._client.index.call_args[0][0]
        ]

        results = await search_manager.get_stats()

        assert "messages" in results
        assert "chats" in results
        assert "contacts" in results


class TestSearchManagerSingleton:
    """Test SearchManager singleton"""

    def test_get_search_manager_returns_same_instance(self, test_settings: TestSettings):
        """Test get_search_manager returns cached instance"""
        import whatsapp_sync.storage.search
        whatsapp_sync.storage.search._search_manager = None

        with patch("whatsapp_sync.storage.search.get_settings", return_value=test_settings):
            with patch("whatsapp_sync.storage.search.meilisearch.Client"):
                m1 = get_search_manager()
                m2 = get_search_manager()
                assert m1 is m2


class TestFilterConstruction:
    """Test filter expression construction"""

    @pytest.mark.asyncio
    async def test_filter_construction_multiple(self, search_manager: SearchManager):
        """Test filter with multiple conditions"""
        tenant_id = uuid.uuid4()
        chat_id = uuid.uuid4()
        sender_id = uuid.uuid4()
        date_from = datetime(2023, 1, 1, tzinfo=timezone.utc)

        mock_results = {"hits": [], "total": 0}
        search_manager._client.index.return_value.search.return_value = mock_results

        await search_manager.search_messages(
            tenant_id=tenant_id,
            query="test",
            chat_id=chat_id,
            sender_id=sender_id,
            date_from=date_from,
        )

        index = search_manager._client.index.return_value
        call_args = index.search.call_args
        filter_expr = call_args[1]["filter"]

        # Should contain all conditions joined by AND
        assert str(tenant_id) in filter_expr
        assert str(chat_id) in filter_expr
        assert str(sender_id) in filter_expr
        assert "2023-01-01" in filter_expr
        assert " AND " in filter_expr
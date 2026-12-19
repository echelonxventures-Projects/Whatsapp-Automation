"""
Unit tests for domain models.
Tests model creation, relationships, constraints, and validation.
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from whatsapp_sync.domain.models import (
    AuditAction,
    AuditLog,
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
    Session,
    Subscription,
    SubscriptionStatus,
    Tenant,
    User,
    APIKey,
    Base,
)


class TestTenantModel:
    """Test Tenant model"""

    @pytest.mark.asyncio
    async def test_create_tenant(self, db_session):
        """Test creating a tenant"""
        tenant = Tenant(
            name="Test Tenant",
            slug="test-tenant",
            domain="test.example.com",
            description="A test tenant",
            is_active=True,
            settings={"key": "value"},
        )
        db_session.add(tenant)
        await db_session.commit()

        assert tenant.id is not None
        assert tenant.name == "Test Tenant"
        assert tenant.slug == "test-tenant"
        assert tenant.domain == "test.example.com"
        assert tenant.is_active is True
        assert tenant.settings == {"key": "value"}
        assert tenant.created_at is not None
        assert tenant.updated_at is not None

    @pytest.mark.asyncio
    async def test_tenant_slug_unique(self, db_session):
        """Test tenant slug must be unique"""
        tenant1 = Tenant(name="Tenant 1", slug="unique-slug")
        tenant2 = Tenant(name="Tenant 2", slug="unique-slug")
        db_session.add(tenant1)
        await db_session.commit()

        db_session.add(tenant2)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_tenant_domain_unique(self, db_session):
        """Test tenant domain must be unique"""
        tenant1 = Tenant(name="Tenant 1", slug="tenant-1", domain="example.com")
        tenant2 = Tenant(name="Tenant 2", slug="tenant-2", domain="example.com")
        db_session.add(tenant1)
        await db_session.commit()

        db_session.add(tenant2)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_tenant_relationships(self, db_session, factory):
        """Test tenant relationships"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant)
        await db_session.commit()

        # Refresh to load relationships
        await db_session.refresh(tenant, ["users", "contacts", "chats"])

        assert user in tenant.users
        assert contact in tenant.contacts
        assert chat in tenant.chats


class TestUserModel:
    """Test User model"""

    @pytest.mark.asyncio
    async def test_create_user(self, db_session, factory):
        """Test creating a user"""
        tenant = await factory.create_tenant()
        user = User(
            tenant_id=tenant.id,
            email="test@example.com",
            username="testuser",
            full_name="Test User",
            password_hash="hashed_password",
            is_active=True,
            is_superuser=False,
            is_verified=True,
            preferences={"role": "admin"},
            timezone="UTC",
            locale="en",
        )
        db_session.add(user)
        await db_session.commit()

        assert user.id is not None
        assert user.email == "test@example.com"
        assert user.username == "testuser"
        assert user.full_name == "Test User"
        assert user.is_active is True
        assert user.is_superuser is False
        assert user.is_verified is True
        assert user.preferences == {"role": "admin"}

    @pytest.mark.asyncio
    async def test_user_tenant_email_unique(self, db_session, factory):
        """Test user email unique per tenant"""
        tenant = await factory.create_tenant()
        user1 = User(tenant_id=tenant.id, email="same@test.com", username="user1", password_hash="hash")
        user2 = User(tenant_id=tenant.id, email="same@test.com", username="user2", password_hash="hash")
        db_session.add(user1)
        await db_session.commit()

        db_session.add(user2)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_user_tenant_username_unique(self, db_session, factory):
        """Test user username unique per tenant"""
        tenant = await factory.create_tenant()
        user1 = User(tenant_id=tenant.id, email="user1@test.com", username="sameuser", password_hash="hash")
        user2 = User(tenant_id=tenant.id, email="user2@test.com", username="sameuser", password_hash="hash")
        db_session.add(user1)
        await db_session.commit()

        db_session.add(user2)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_user_same_email_different_tenants(self, db_session, factory):
        """Test same email allowed in different tenants"""
        tenant1 = await factory.create_tenant(slug="tenant1")
        tenant2 = await factory.create_tenant(slug="tenant2")
        user1 = User(tenant_id=tenant1.id, email="same@test.com", username="user1", password_hash="hash")
        user2 = User(tenant_id=tenant2.id, email="same@test.com", username="user2", password_hash="hash")
        db_session.add_all([user1, user2])
        await db_session.commit()

        assert user1.id is not None
        assert user2.id is not None

    @pytest.mark.asyncio
    async def test_user_soft_delete(self, db_session, factory):
        """Test user soft delete"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        user.is_deleted = True
        user.deleted_at = datetime.now(timezone.utc)
        await db_session.commit()

        # Query with is_deleted filter
        stmt = select(User).where(User.is_deleted == False)
        result = await db_session.execute(stmt)
        users = result.scalars().all()
        assert user not in users


class TestContactModel:
    """Test Contact model"""

    @pytest.mark.asyncio
    async def test_create_contact(self, db_session, factory):
        """Test creating a contact"""
        tenant = await factory.create_tenant()
        contact = Contact(
            tenant_id=tenant.id,
            wa_id="5551234567@c.us",
            phone_normalized="+15551234567",
            phone_raw="(555) 123-4567",
            name="John Doe",
            push_name="John",
            contact_type=ContactType.INDIVIDUAL,
            is_business=False,
            source="whatsapp_export",
        )
        db_session.add(contact)
        await db_session.commit()

        assert contact.id is not None
        assert contact.wa_id == "5551234567@c.us"
        assert contact.phone_normalized == "+15551234567"
        assert contact.contact_type == ContactType.INDIVIDUAL

    @pytest.mark.asyncio
    async def test_contact_tenant_wa_id_unique(self, db_session, factory):
        """Test contact wa_id unique per tenant"""
        tenant = await factory.create_tenant()
        contact1 = Contact(tenant_id=tenant.id, wa_id="5551234567@c.us", source="test")
        contact2 = Contact(tenant_id=tenant.id, wa_id="5551234567@c.us", source="test")
        db_session.add(contact1)
        await db_session.commit()

        db_session.add(contact2)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_contact_phone_format_constraint(self, db_session, factory):
        """Test phone_normalized format constraint"""
        tenant = await factory.create_tenant()
        contact = Contact(
            tenant_id=tenant.id,
            wa_id="5551234567@c.us",
            phone_normalized="invalid-phone",  # Should fail constraint
            source="test",
        )
        db_session.add(contact)
        with pytest.raises(IntegrityError):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_contact_types(self, db_session, factory):
        """Test different contact types"""
        tenant = await factory.create_tenant()

        individual = Contact(tenant_id=tenant.id, wa_id="1@c.us", contact_type=ContactType.INDIVIDUAL, source="test")
        group = Contact(tenant_id=tenant.id, wa_id="2@g.us", contact_type=ContactType.GROUP, source="test")
        business = Contact(tenant_id=tenant.id, wa_id="3@c.us", contact_type=ContactType.BUSINESS, source="test")

        db_session.add_all([individual, group, business])
        await db_session.commit()

        assert individual.contact_type == ContactType.INDIVIDUAL
        assert group.contact_type == ContactType.GROUP
        assert business.contact_type == ContactType.BUSINESS


class TestChatModel:
    """Test Chat model"""

    @pytest.mark.asyncio
    async def test_create_chat(self, db_session, factory):
        """Test creating a chat"""
        tenant = await factory.create_tenant()
        chat = Chat(
            tenant_id=tenant.id,
            wa_id="5551234567@c.us",
            name="Test Chat",
            chat_type=ContactType.INDIVIDUAL,
            is_archived=False,
            is_pinned=True,
            source="test",
        )
        db_session.add(chat)
        await db_session.commit()

        assert chat.id is not None
        assert chat.wa_id == "5551234567@c.us"
        assert chat.chat_type == ContactType.INDIVIDUAL
        assert chat.is_archived is False
        assert chat.is_pinned is True

    @pytest.mark.asyncio
    async def test_chat_tenant_wa_id_unique(self, db_session, factory):
        """Test chat wa_id unique per tenant"""
        tenant = await factory.create_tenant()
        chat1 = Chat(tenant_id=tenant.id, wa_id="5551234567@c.us", source="test")
        chat2 = Chat(tenant_id=tenant.id, wa_id="5551234567@c.us", source="test")
        db_session.add(chat1)
        await db_session.commit()

        db_session.add(chat2)
        with pytest.raises(IntegrityError):
            await db_session.commit()


class TestMessageModel:
    """Test Message model"""

    @pytest.mark.asyncio
    async def test_create_message(self, db_session, factory):
        """Test creating a message"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        message = Message(
            tenant_id=tenant.id,
            chat_id=chat.id,
            sender_id=contact.id,
            wa_message_id="msg123",
            wa_chat_id=chat.wa_id,
            wa_sender_id=contact.wa_id,
            text="Hello world",
            message_type=MessageType.TEXT,
            direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
            is_from_me=False,
        )
        db_session.add(message)
        await db_session.commit()

        assert message.id is not None
        assert message.text == "Hello world"
        assert message.message_type == MessageType.TEXT
        assert message.direction == MessageDirection.INBOUND
        assert message.is_from_me is False

    @pytest.mark.asyncio
    async def test_message_types(self, db_session, factory):
        """Test different message types"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        for msg_type in MessageType:
            message = Message(
                tenant_id=tenant.id,
                chat_id=chat.id,
                sender_id=contact.id,
                wa_message_id=f"msg_{msg_type.value}",
                wa_chat_id=chat.wa_id,
                wa_sender_id=contact.wa_id,
                text=f"Message of type {msg_type.value}",
                message_type=msg_type,
                direction=MessageDirection.INBOUND,
                timestamp=datetime.now(timezone.utc),
            )
            db_session.add(message)

        await db_session.commit()

    @pytest.mark.asyncio
    async def test_message_directions(self, db_session, factory):
        """Test message directions"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        inbound = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="inbound1", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            text="Inbound", message_type=MessageType.TEXT, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
        )
        outbound = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="outbound1", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            text="Outbound", message_type=MessageType.TEXT, direction=MessageDirection.OUTBOUND,
            timestamp=datetime.now(timezone.utc),
        )
        system = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=None,
            wa_message_id="system1", wa_chat_id=chat.wa_id, wa_sender_id=None,
            text="System", message_type=MessageType.SYSTEM, direction=MessageDirection.SYSTEM,
            timestamp=datetime.now(timezone.utc),
        )
        db_session.add_all([inbound, outbound, system])
        await db_session.commit()

        assert inbound.direction == MessageDirection.INBOUND
        assert outbound.direction == MessageDirection.OUTBOUND
        assert system.direction == MessageDirection.SYSTEM

    @pytest.mark.asyncio
    async def test_message_reply_threading(self, db_session, factory):
        """Test message reply_to threading"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        original = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="original", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            text="Original message", message_type=MessageType.TEXT, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
        )
        db_session.add(original)
        await db_session.flush()

        reply = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="reply", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            text="Reply to original", message_type=MessageType.TEXT, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
            reply_to_message_id=original.id,
        )
        db_session.add(reply)
        await db_session.commit()

        assert reply.reply_to_message_id == original.id


class TestMediaModel:
    """Test Media model"""

    @pytest.mark.asyncio
    async def test_create_media(self, db_session, factory):
        """Test creating a media record"""
        tenant = await factory.create_tenant()
        media = Media(
            tenant_id=tenant.id,
            wa_media_id="media123",
            filename="test.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE,
            file_size=1024,
            sha256_hash="abc123",
            storage_path="tenants/1/media/abc123.jpg",
            storage_bucket="test-bucket",
        )
        db_session.add(media)
        await db_session.commit()

        assert media.id is not None
        assert media.filename == "test.jpg"
        assert media.mime_type == "image/jpeg"
        assert media.media_type == MessageType.IMAGE

    @pytest.mark.asyncio
    async def test_media_sha256_unique_per_tenant(self, db_session, factory):
        """Test media sha256_hash unique per tenant"""
        tenant = await factory.create_tenant()
        media1 = Media(
            tenant_id=tenant.id, wa_media_id="m1", filename="a.jpg", mime_type="image/jpeg",
            media_type=MessageType.IMAGE, file_size=100, sha256_hash="samehash",
            storage_path="path1", storage_bucket="bucket",
        )
        media2 = Media(
            tenant_id=tenant.id, wa_media_id="m2", filename="b.jpg", mime_type="image/jpeg",
            media_type=MessageType.IMAGE, file_size=200, sha256_hash="samehash",
            storage_path="path2", storage_bucket="bucket",
        )
        db_session.add(media1)
        await db_session.commit()

        db_session.add(media2)
        with pytest.raises(IntegrityError):
            await db_session.commit()


class TestSubscriptionModel:
    """Test Subscription model"""

    @pytest.mark.asyncio
    async def test_create_subscription(self, db_session, factory):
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
        db_session.add(connector)
        await db_session.flush()

        subscription = Subscription(
            tenant_id=tenant.id,
            connector_id=connector.id,
            name="Test Subscription",
            config={"export_path": "/exports"},
            selection_policy={},
            filters={},
            schedule_cron="0 * * * *",
            status=SubscriptionStatus.ACTIVE,
        )
        db_session.add(subscription)
        await db_session.commit()

        assert subscription.id is not None
        assert subscription.name == "Test Subscription"
        assert subscription.status == SubscriptionStatus.ACTIVE


class TestConnectorModel:
    """Test Connector model"""

    @pytest.mark.asyncio
    async def test_create_connector(self, db_session, factory):
        """Test creating a connector"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id,
            name="WhatsApp Export",
            connector_type=ConnectorType.WHATSAPP_EXPORT,
            version="1.0.0",
            capabilities=["discover_chats", "fetch_messages", "fetch_media"],
            config_schema={"type": "object", "properties": {"export_path": {"type": "string"}}},
            default_config={"export_path": "./exports"},
            auth_type="none",
            is_builtin=True,
            is_active=True,
        )
        db_session.add(connector)
        await db_session.commit()

        assert connector.id is not None
        assert connector.connector_type == ConnectorType.WHATSAPP_EXPORT
        assert "discover_chats" in connector.capabilities


class TestIngestionJobModel:
    """Test IngestionJob model"""

    @pytest.mark.asyncio
    async def test_create_ingestion_job(self, db_session, factory):
        """Test creating an ingestion job"""
        tenant = await factory.create_tenant()
        connector = Connector(
            tenant_id=tenant.id, name="Test", connector_type=ConnectorType.WHATSAPP_EXPORT,
            capabilities=[], config_schema={}, default_config={}, is_builtin=True,
        )
        db_session.add(connector)
        await db_session.flush()

        job = IngestionJob(
            tenant_id=tenant.id,
            connector_id=connector.id,
            triggered_by="manual",
            status=IngestionStatus.RUNNING,
            started_at=datetime.now(timezone.utc),
            config_snapshot={},
        )
        db_session.add(job)
        await db_session.commit()

        assert job.id is not None
        assert job.status == IngestionStatus.RUNNING
        assert job.started_at is not None


class TestAuditLogModel:
    """Test AuditLog model"""

    @pytest.mark.asyncio
    async def test_create_audit_log(self, db_session, factory):
        """Test creating an audit log"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        audit = AuditLog(
            tenant_id=tenant.id,
            user_id=user.id,
            action=AuditAction.CREATE,
            resource_type="contact",
            resource_id=uuid.uuid4(),
            new_values={"name": "Test"},
            ip_address="127.0.0.1",
        )
        db_session.add(audit)
        await db_session.commit()

        assert audit.id is not None
        assert audit.action == AuditAction.CREATE
        assert audit.resource_type == "contact"
        assert audit.new_values == {"name": "Test"}


class TestAPIKeyModel:
    """Test APIKey model"""

    @pytest.mark.asyncio
    async def test_create_api_key(self, db_session, factory):
        """Test creating an API key"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        api_key = APIKey(
            tenant_id=tenant.id,
            user_id=user.id,
            name="Test Key",
            key_prefix="wa_abc123",
            key_hash="hash123",
            scopes=["contact:read", "chat:read"],
        )
        db_session.add(api_key)
        await db_session.commit()

        assert api_key.id is not None
        assert api_key.key_prefix == "wa_abc123"
        assert api_key.scopes == ["contact:read", "chat:read"]

    @pytest.mark.asyncio
    async def test_api_key_hash_unique(self, db_session, factory):
        """Test API key hash must be unique"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        key1 = APIKey(tenant_id=tenant.id, user_id=user.id, name="Key 1", key_prefix="wa_1", key_hash="samehash", scopes=[])
        key2 = APIKey(tenant_id=tenant.id, user_id=user.id, name="Key 2", key_prefix="wa_2", key_hash="samehash", scopes=[])
        db_session.add(key1)
        await db_session.commit()

        db_session.add(key2)
        with pytest.raises(IntegrityError):
            await db_session.commit()


class TestSessionModel:
    """Test Session model"""

    @pytest.mark.asyncio
    async def test_create_session(self, db_session, factory):
        """Test creating a session"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant)
        await db_session.commit()

        session = Session(
            user_id=user.id,
            token_hash="access_hash",
            refresh_token_hash="refresh_hash",
            user_agent="Test Agent",
            ip_address="127.0.0.1",
            expires_at=datetime.now(timezone.utc),
        )
        db_session.add(session)
        await db_session.commit()

        assert session.id is not None
        assert session.user_id == user.id
        assert session.revoked_at is None


class TestChatParticipantModel:
    """Test ChatParticipant model"""

    @pytest.mark.asyncio
    async def test_create_chat_participant(self, db_session, factory):
        """Test creating chat participant"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant)
        await db_session.commit()

        participant = ChatParticipant(
            chat_id=chat.id,
            contact_id=contact.id,
            is_admin=True,
            is_creator=True,
            joined_at=datetime.now(timezone.utc),
        )
        db_session.add(participant)
        await db_session.commit()

        assert participant.id is not None
        assert participant.chat_id == chat.id
        assert participant.contact_id == contact.id
        assert participant.is_admin is True

    @pytest.mark.asyncio
    async def test_chat_participant_unique(self, db_session, factory):
        """Test chat-participant combination unique"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant)
        await db_session.commit()

        p1 = ChatParticipant(chat_id=chat.id, contact_id=contact.id)
        p2 = ChatParticipant(chat_id=chat.id, contact_id=contact.id)
        db_session.add(p1)
        await db_session.commit()

        db_session.add(p2)
        with pytest.raises(IntegrityError):
            await db_session.commit()


class TestModelRelationships:
    """Test model relationships"""

    @pytest.mark.asyncio
    async def test_tenant_user_relationship(self, db_session, factory):
        """Test tenant -> users relationship"""
        tenant = await factory.create_tenant()
        user1 = await factory.create_user(tenant, email="user1@test.com")
        user2 = await factory.create_user(tenant, email="user2@test.com")
        await db_session.commit()

        await db_session.refresh(tenant, ["users"])
        assert len(tenant.users) == 2

    @pytest.mark.asyncio
    async def test_chat_participants_relationship(self, db_session, factory):
        """Test chat -> participants relationship"""
        tenant = await factory.create_tenant()
        contact1 = await factory.create_contact(tenant)
        contact2 = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact1, contact2])
        await db_session.commit()

        await db_session.refresh(chat, ["participants"])
        assert len(chat.participants) == 2

    @pytest.mark.asyncio
    async def test_message_sender_relationship(self, db_session, factory):
        """Test message -> sender relationship"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        message = await factory.create_message(tenant, chat, sender=contact)
        await db_session.commit()

        await db_session.refresh(message, ["sender"])
        assert message.sender is not None
        assert message.sender.id == contact.id

    @pytest.mark.asyncio
    async def test_message_media_relationship(self, db_session, factory):
        """Test message -> media relationship"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        media = await factory.create_media(tenant)
        await db_session.commit()

        message = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="msg1", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            text="With media", message_type=MessageType.IMAGE, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc), media_id=media.id,
        )
        db_session.add(message)
        await db_session.commit()

        await db_session.refresh(message, ["media"])
        assert message.media is not None
        assert message.media.id == media.id


class TestJSONBFields:
    """Test JSONB field handling"""

    @pytest.mark.asyncio
    async def test_user_preferences_jsonb(self, db_session, factory):
        """Test user preferences JSONB"""
        tenant = await factory.create_tenant()
        user = User(
            tenant_id=tenant.id, email="test@test.com", username="test",
            password_hash="hash", preferences={"theme": "dark", "notifications": True},
        )
        db_session.add(user)
        await db_session.commit()

        assert user.preferences["theme"] == "dark"
        assert user.preferences["notifications"] is True

    @pytest.mark.asyncio
    async def test_message_structured_content_jsonb(self, db_session, factory):
        """Test message structured_content JSONB"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        message = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="msg1", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            message_type=MessageType.LOCATION, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
            structured_content={"latitude": 37.7749, "longitude": -122.4194, "name": "San Francisco"},
        )
        db_session.add(message)
        await db_session.commit()

        assert message.structured_content["latitude"] == 37.7749
        assert message.structured_content["name"] == "San Francisco"

    @pytest.mark.asyncio
    async def test_message_reactions_jsonb(self, db_session, factory):
        """Test message reactions JSONB array"""
        tenant = await factory.create_tenant()
        contact = await factory.create_contact(tenant)
        chat = await factory.create_chat(tenant, participants=[contact])
        await db_session.commit()

        message = Message(
            tenant_id=tenant.id, chat_id=chat.id, sender_id=contact.id,
            wa_message_id="msg1", wa_chat_id=chat.wa_id, wa_sender_id=contact.wa_id,
            message_type=MessageType.TEXT, direction=MessageDirection.INBOUND,
            timestamp=datetime.now(timezone.utc),
            reactions=[{"emoji": "👍", "count": 5}, {"emoji": "❤️", "count": 3}],
        )
        db_session.add(message)
        await db_session.commit()

        assert len(message.reactions) == 2
        assert message.reactions[0]["emoji"] == "👍"
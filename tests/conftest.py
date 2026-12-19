"""
Shared pytest fixtures for WhatsApp Automation Platform tests.
Provides async database, test client, mock services, and sample data factories.
"""

import asyncio
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncGenerator, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from whatsapp_sync.config import Settings, get_settings
from whatsapp_sync.domain.models import (
    AuditAction,
    Base,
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
    Session as UserSession,
    Subscription,
    SubscriptionStatus,
    Tenant,
    User,
    APIKey,
)
from whatsapp_sync.security.auth import AuthManager, get_auth_manager
from whatsapp_sync.security.encryption import EncryptionManager, get_encryption_manager
from whatsapp_sync.security.rbac import PolicyEngine, get_policy_engine
from whatsapp_sync.security.audit import AuditLogger, get_audit_logger
from whatsapp_sync.ingestion.manager import IngestionManager
from whatsapp_sync.storage.database import DatabaseManager, get_database_manager
from whatsapp_sync.storage.object_storage import LocalStorage, ObjectStorageManager, get_object_storage
from whatsapp_sync.storage.search import SearchManager, get_search_manager
from whatsapp_sync.api.main import create_app


# =========================================================================
# Test Configuration
# =========================================================================

class TestSettings(Settings):
    """Test-specific settings"""
    app_env: str = "testing"
    app_debug: bool = True
    database_url: str = "sqlite+aiosqlite:///:memory:"
    secret_key: str = "test-secret-key-32-characters-long!!"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7
    encryption_key: str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    field_encryption_algorithm: str = "AES-256-GCM"
    storage_type: str = "local"
    storage_local_path: str = "/tmp/test_media"
    meilisearch_url: str = "http://localhost:7700"
    meilisearch_api_key: str = "test-key"
    enable_multi_tenancy: bool = True
    enable_full_text_search: bool = False  # Disable for unit tests
    enable_media_processing: bool = False
    enable_webhooks: bool = False
    enable_audit_log: bool = True
    enable_rate_limiting: bool = False
    whatsapp_business_api_url: Optional[str] = None
    whatsapp_business_api_token: Optional[str] = None
    telegram_bot_token: Optional[str] = None


@pytest.fixture(scope="session")
def test_settings() -> TestSettings:
    """Test settings instance"""
    return TestSettings()


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# =========================================================================
# Database Fixtures
# =========================================================================

@pytest_asyncio.fixture(scope="function")
async def async_engine(test_settings: TestSettings):
    """Create async database engine for testing"""
    engine = create_async_engine(
        test_settings.database_url,
        echo=False,
        poolclass=NullPool,
    )

    # Create all tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    # Cleanup
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def async_session_factory(async_engine) -> async_sessionmaker[AsyncSession]:
    """Create async session factory"""
    return async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


@pytest_asyncio.fixture(scope="function")
async def db_session(async_session_factory) -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional database session for tests"""
    async with async_session_factory() as session:
        yield session
        await session.rollback()


@pytest_asyncio.fixture(scope="function")
async def db_manager(async_engine, test_settings):
    """Database manager instance for testing"""
    manager = DatabaseManager(test_settings)
    manager._engine = async_engine
    manager._session_factory = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    yield manager
    await manager.close()


# =========================================================================
# Test Data Factories
# =========================================================================

class TestDataFactory:
    """Factory for creating test data"""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._tenant_counter = 0
        self._user_counter = 0
        self._contact_counter = 0
        self._chat_counter = 0
        self._message_counter = 0

    async def create_tenant(
        self,
        name: str = None,
        slug: str = None,
        domain: str = None,
        is_active: bool = True,
    ) -> Tenant:
        """Create a test tenant"""
        self._tenant_counter += 1
        tenant = Tenant(
            name=name or f"Test Tenant {self._tenant_counter}",
            slug=slug or f"test-tenant-{self._tenant_counter}",
            domain=domain or f"tenant{self._tenant_counter}.test.local",
            is_active=is_active,
            settings={},
        )
        self.session.add(tenant)
        await self.session.flush()
        return tenant

    async def create_user(
        self,
        tenant: Tenant,
        email: str = None,
        username: str = None,
        full_name: str = None,
        password: str = "testpassword123",
        is_active: bool = True,
        is_superuser: bool = False,
        is_verified: bool = True,
        role: str = "viewer",
    ) -> User:
        """Create a test user"""
        self._user_counter += 1
        auth = get_auth_manager()
        user = User(
            tenant_id=tenant.id,
            email=email or f"user{self._user_counter}@test.com",
            username=username or f"user{self._user_counter}",
            full_name=full_name or f"Test User {self._user_counter}",
            password_hash=auth.hash_password(password),
            is_active=is_active,
            is_superuser=is_superuser,
            is_verified=is_verified,
            preferences={"role": role},
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def create_api_key(
        self,
        user: User,
        name: str = "Test API Key",
        scopes: list[str] = None,
        expires_in_days: int = 30,
    ) -> tuple[APIKey, str]:
        """Create a test API key and return (api_key, plain_key)"""
        auth = get_auth_manager()
        plain_key, key_hash = auth.generate_api_key()

        api_key = APIKey(
            tenant_id=user.tenant_id,
            user_id=user.id,
            name=name,
            key_prefix=plain_key[:8],
            key_hash=key_hash,
            scopes=scopes or ["contact:read", "chat:read", "message:read"],
            expires_at=datetime.now(timezone.utc) + timedelta(days=expires_in_days),
        )
        self.session.add(api_key)
        await self.session.flush()
        return api_key, plain_key

    async def create_contact(
        self,
        tenant: Tenant,
        name: str = None,
        phone_normalized: str = None,
        push_name: str = None,
        contact_type: ContactType = ContactType.INDIVIDUAL,
        wa_id: str = None,
    ) -> Contact:
        """Create a test contact"""
        self._contact_counter += 1
        contact = Contact(
            tenant_id=tenant.id,
            wa_id=wa_id or f"5551234{self._contact_counter:03d}@c.us",
            phone_normalized=phone_normalized or f"+15551234{self._contact_counter:03d}",
            phone_raw=f"(555) 123-4{self._contact_counter:03d}",
            name=name or f"Contact {self._contact_counter}",
            push_name=push_name or f"Contact {self._contact_counter}",
            contact_type=contact_type,
            source="test",
            source_data={},
        )
        self.session.add(contact)
        await self.session.flush()
        return contact

    async def create_chat(
        self,
        tenant: Tenant,
        name: str = None,
        chat_type: ContactType = ContactType.INDIVIDUAL,
        participants: list[Contact] = None,
        is_archived: bool = False,
        is_pinned: bool = False,
    ) -> Chat:
        """Create a test chat"""
        self._chat_counter += 1
        chat = Chat(
            tenant_id=tenant.id,
            wa_id=f"chat{self._chat_counter}@c.us" if chat_type == ContactType.INDIVIDUAL else f"group{self._chat_counter}@g.us",
            name=name or f"Chat {self._chat_counter}",
            chat_type=chat_type,
            is_archived=is_archived,
            is_pinned=is_pinned,
            source="test",
            source_data={},
            last_message_at=datetime.now(timezone.utc),
            message_count=0,
            unread_count=0,
        )
        self.session.add(chat)
        await self.session.flush()

        # Add participants
        if participants:
            for i, contact in enumerate(participants):
                participant = ChatParticipant(
                    chat_id=chat.id,
                    contact_id=contact.id,
                    is_admin=(i == 0),
                    is_creator=(i == 0),
                    joined_at=datetime.now(timezone.utc),
                )
                self.session.add(participant)

        await self.session.flush()
        return chat

    async def create_message(
        self,
        tenant: Tenant,
        chat: Chat,
        sender: Contact = None,
        text: str = "Test message",
        message_type: MessageType = MessageType.TEXT,
        direction: MessageDirection = MessageDirection.INBOUND,
        is_from_me: bool = False,
        timestamp: datetime = None,
        wa_message_id: str = None,
        structured_content: dict = None,
        reactions: list = None,
    ) -> Message:
        """Create a test message"""
        self._message_counter += 1
        message = Message(
            tenant_id=tenant.id,
            chat_id=chat.id,
            sender_id=sender.id if sender else None,
            wa_message_id=wa_message_id or f"msg{self._message_counter}",
            wa_chat_id=chat.wa_id,
            wa_sender_id=sender.wa_id if sender else "unknown@c.us",
            text=text,
            message_type=message_type,
            direction=direction,
            timestamp=timestamp or datetime.now(timezone.utc),
            is_from_me=is_from_me,
            structured_content=structured_content or {},
            reactions=reactions or [],
            source="test",
            source_data={},
        )
        self.session.add(message)
        await self.session.flush()
        return message

    async def create_media(
        self,
        tenant: Tenant,
        filename: str = "test.jpg",
        mime_type: str = "image/jpeg",
        media_type: MessageType = MessageType.IMAGE,
        file_size: int = 1024,
    ) -> Media:
        """Create a test media record"""
        import hashlib
        sha256_hash = hashlib.sha256(f"{filename}{file_size}".encode()).hexdigest()

        media = Media(
            tenant_id=tenant.id,
            wa_media_id=f"media_{sha256_hash[:16]}",
            filename=filename,
            mime_type=mime_type,
            media_type=media_type,
            file_size=file_size,
            sha256_hash=sha256_hash,
            storage_path=f"tenants/{tenant.id}/media/{sha256_hash[:16]}{Path(filename).suffix}",
            storage_bucket="test-bucket",
            storage_provider="local",
        )
        self.session.add(media)
        await self.session.flush()
        return media


@pytest_asyncio.fixture(scope="function")
async def factory(db_session: AsyncSession) -> TestDataFactory:
    """Test data factory fixture"""
    return TestDataFactory(db_session)


# =========================================================================
# Mock Services
# =========================================================================

@pytest.fixture
def mock_s3_storage():
    """Mock S3-compatible object storage"""
    storage = AsyncMock(spec=ObjectStorageManager)
    storage.put_media = AsyncMock(return_value=("s3://test-bucket/key", "key"))
    storage.get_media_url = AsyncMock(return_value="https://test-bucket.s3.amazonaws.com/key?signed")
    storage.delete_media = AsyncMock(return_value=True)
    storage.storage = AsyncMock()
    storage.storage.put_object = AsyncMock(return_value="s3://test-bucket/key")
    storage.storage.get_object = AsyncMock(return_value=b"test data")
    storage.storage.get_presigned_url = AsyncMock(return_value="https://test-bucket.s3.amazonaws.com/key?signed")
    storage.storage.object_exists = AsyncMock(return_value=True)
    storage.storage.delete_object = AsyncMock(return_value=True)
    return storage


@pytest.fixture
def mock_search_manager():
    """Mock Meilisearch search manager"""
    search = AsyncMock(spec=SearchManager)
    search.initialize_indexes = AsyncMock()
    search.index_message = AsyncMock()
    search.index_messages_batch = AsyncMock()
    search.search_messages = AsyncMock(return_value={"hits": [], "total": 0})
    search.search_chats = AsyncMock(return_value={"hits": [], "total": 0})
    search.search_contacts = AsyncMock(return_value={"hits": [], "total": 0})
    search.delete_message = AsyncMock()
    search.delete_chat = AsyncMock()
    search.delete_contact = AsyncMock()
    search.health_check = AsyncMock(return_value=True)
    search.get_stats = AsyncMock(return_value={
        "messages": {"numberOfDocuments": 0},
        "chats": {"numberOfDocuments": 0},
        "contacts": {"numberOfDocuments": 0},
    })
    return search


@pytest.fixture
def mock_whatsapp_business_api():
    """Mock WhatsApp Business API client"""
    with patch("whatsapp_sync.api.routes.ingestion.WhatsAppBusinessAPIClient") as mock:
        client = AsyncMock()
        client.send_message = AsyncMock(return_value={"message_id": "test-msg-id"})
        client.get_media = AsyncMock(return_value=b"media data")
        client.upload_media = AsyncMock(return_value={"media_id": "test-media-id"})
        mock.return_value = client
        yield client


@pytest.fixture
def mock_telegram_bot():
    """Mock Telegram Bot API client"""
    with patch("telegram.Bot") as mock:
        bot = AsyncMock()
        bot.send_message = AsyncMock(return_value=MagicMock(message_id=123))
        bot.get_file = AsyncMock(return_value=MagicMock(file_path="path/to/file"))
        mock.return_value = bot
        yield bot


# =========================================================================
# Security Fixtures
# =========================================================================

@pytest.fixture
def auth_manager(test_settings: TestSettings) -> AuthManager:
    """Auth manager for testing"""
    return AuthManager(test_settings)


@pytest.fixture
def encryption_manager(test_settings: TestSettings) -> EncryptionManager:
    """Encryption manager for testing"""
    return EncryptionManager(test_settings)


@pytest.fixture
def policy_engine(test_settings: TestSettings) -> PolicyEngine:
    """Policy engine for testing"""
    return PolicyEngine(test_settings)


@pytest.fixture
def audit_logger(test_settings: TestSettings, db_session: AsyncSession) -> AuditLogger:
    """Audit logger for testing"""
    logger = AuditLogger(test_settings)
    logger.db._engine = db_session.bind
    logger.db._session_factory = lambda: db_session
    return logger


# =========================================================================
# API Test Client
# =========================================================================

@pytest_asyncio.fixture(scope="function")
async def app(test_settings: TestSettings, async_engine):
    """Create FastAPI app for testing"""
    # Override settings
    import whatsapp_sync.config
    original_get_settings = whatsapp_sync.config.get_settings
    whatsapp_sync.config.get_settings = lambda: test_settings

    # Override database manager
    import whatsapp_sync.storage.database
    original_db_manager = whatsapp_sync.storage.database.get_database_manager

    manager = DatabaseManager(test_settings)
    manager._engine = async_engine
    manager._session_factory = async_sessionmaker(
        async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    whatsapp_sync.storage.database.get_database_manager = lambda: manager

    # Create app
    test_app = create_app()

    yield test_app

    # Cleanup
    await manager.close()
    whatsapp_sync.config.get_settings = original_get_settings
    whatsapp_sync.storage.database.get_database_manager = original_db_manager


@pytest_asyncio.fixture(scope="function")
async def async_client(app) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client for API testing"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture(scope="function")
async def authenticated_client(
    async_client: AsyncClient,
    factory: TestDataFactory,
    test_settings: TestSettings,
) -> AsyncClient:
    """Authenticated client with valid JWT token"""
    # Create tenant and user
    tenant = await factory.create_tenant()
    user = await factory.create_user(tenant, role="tenant_admin")
    await factory.session.commit()

    # Login to get tokens
    response = await async_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "testpassword123"},
    )
    assert response.status_code == 200
    tokens = response.json()

    # Set authorization header
    async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
    async_client.headers["X-Tenant-ID"] = str(tenant.id)

    return async_client


@pytest_asyncio.fixture(scope="function")
async def api_key_client(
    async_client: AsyncClient,
    factory: TestDataFactory,
) -> tuple[AsyncClient, str]:
    """Client authenticated with API key"""
    tenant = await factory.create_tenant()
    user = await factory.create_user(tenant, role="api_client")
    api_key_obj, plain_key = await factory.create_api_key(user)
    await factory.session.commit()

    async_client.headers["X-API-Key"] = plain_key
    async_client.headers["X-Tenant-ID"] = str(tenant.id)

    return async_client, plain_key


# =========================================================================
# Sample Data Fixtures
# =========================================================================

@pytest.fixture
def sample_whatsapp_export() -> str:
    """Sample WhatsApp chat export content"""
    return """[12/25/2023, 10:30:00 AM] John Doe: Hello everyone!
[12/25/2023, 10:31:15] Jane Smith: Hi John! How are you?
[12/25/2023, 10:32:00] John Doe: I'm doing great, thanks for asking.
[12/25/2023, 10:33:45] System: Jane Smith added Alice Johnson
[12/25/2023, 10:35:00] Alice Johnson: Hello everyone! 👋
[12/25/2023, 10:36:30] John Doe: <attached: image.jpg>
[12/25/2023, 10:37:00] Jane Smith: Nice photo!
[12/25/2023, 10:38:15] John Doe: This message was deleted
[12/25/2023, 10:39:00] Alice Johnson: reacted "👍" to your message
[12/25/2023, 10:40:00] Jane Smith: <This message was edited>
[12/25/2023, 10:41:00] John Doe: Check this link: https://maps.google.com/?q=Location
[12/25/2023, 10:42:00] System: You changed the group description
[12/25/2023, 10:43:00] Alice Johnson: Contact card: John Doe
[12/25/2023, 10:44:00] Jane Smith: POLL: What should we eat? Options: Pizza, Burger, Sushi
"""


@pytest.fixture
def sample_whatsapp_export_multiline() -> str:
    """Sample WhatsApp export with multiline messages"""
    return """[12/25/2023, 10:30:00 AM] John Doe: This is a long message
that spans multiple lines
and has several paragraphs.

[12/25/2023, 10:31:15] Jane Smith: Another message
with multiple lines
"""


@pytest.fixture
def sample_media_files(tmp_path: Path) -> dict[str, Path]:
    """Create sample media files for testing"""
    media_dir = tmp_path / "media"
    media_dir.mkdir()

    files = {}

    # Create a small JPEG
    jpeg_path = media_dir / "test.jpg"
    jpeg_path.write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00")
    files["image"] = jpeg_path

    # Create a small MP4
    mp4_path = media_dir / "test.mp4"
    mp4_path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")
    files["video"] = mp4_path

    # Create a small Opus audio
    opus_path = media_dir / "test.opus"
    opus_path.write_bytes(b"OpusHead" + b"\x00" * 100)
    files["audio"] = opus_path

    # Create a PDF
    pdf_path = media_dir / "test.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\n")
    files["document"] = pdf_path

    return files


# =========================================================================
# Cleanup Fixtures
# =========================================================================

@pytest.fixture(autouse=True)
def reset_singletons():
    """Reset singleton instances between tests"""
    import whatsapp_sync.security.auth
    import whatsapp_sync.security.encryption
    import whatsapp_sync.security.rbac
    import whatsapp_sync.security.audit
    import whatsapp_sync.storage.database
    import whatsapp_sync.storage.object_storage
    import whatsapp_sync.storage.search
    import whatsapp_sync.ingestion.manager

    whatsapp_sync.security.auth._auth_manager = None
    whatsapp_sync.security.encryption._encryption_manager = None
    whatsapp_sync.security.rbac._policy_engine = None
    whatsapp_sync.security.audit._audit_logger = None
    whatsapp_sync.storage.database._database_manager = None
    whatsapp_sync.storage.object_storage._object_storage_manager = None
    whatsapp_sync.storage.search._search_manager = None
    whatsapp_sync.ingestion.manager._ingestion_manager = None

    yield

    # Reset after test too
    whatsapp_sync.security.auth._auth_manager = None
    whatsapp_sync.security.encryption._encryption_manager = None
    whatsapp_sync.security.rbac._policy_engine = None
    whatsapp_sync.security.audit._audit_logger = None
    whatsapp_sync.storage.database._database_manager = None
    whatsapp_sync.storage.object_storage._object_storage_manager = None
    whatsapp_sync.storage.search._search_manager = None
    whatsapp_sync.ingestion.manager._ingestion_manager = None


# =========================================================================
# Benchmark Fixtures
# =========================================================================

@pytest.fixture
def benchmark_data(factory: TestDataFactory):
    """Create benchmark dataset"""
    async def _create_benchmark_data():
        tenant = await factory.create_tenant(name="Benchmark Tenant", slug="benchmark")

        # Create 100 contacts
        contacts = []
        for i in range(100):
            contact = await factory.create_contact(
                tenant,
                name=f"Contact {i}",
                phone_normalized=f"+1555100{i:03d}",
            )
            contacts.append(contact)

        # Create 20 chats
        chats = []
        for i in range(20):
            chat = await factory.create_chat(
                tenant,
                name=f"Chat {i}",
                participants=contacts[i*5:(i+1)*5],
            )
            chats.append(chat)

        # Create 1000 messages
        for i in range(1000):
            chat = chats[i % 20]
            sender = contacts[i % 100]
            await factory.create_message(
                tenant,
                chat,
                sender=sender,
                text=f"Message {i} from {sender.name}",
                timestamp=datetime.now(timezone.utc) - timedelta(days=i % 30),
            )

        await factory.session.commit()
        return tenant, contacts, chats

    return _create_benchmark_data


# =========================================================================
# Test Markers
# =========================================================================

def pytest_configure(config):
    """Register custom markers"""
    config.addinivalue_line("markers", "unit: Unit tests")
    config.addinivalue_line("markers", "integration: Integration tests")
    config.addinivalue_line("markers", "contract: Contract tests")
    config.addinivalue_line("markers", "benchmark: Benchmark tests")
    config.addinivalue_line("markers", "slow: Slow running tests")
    config.addinivalue_line("markers", "external: Tests requiring external services")


# =========================================================================
# Async Test Utilities
# =========================================================================

@pytest.fixture
def async_mock():
    """Create an AsyncMock"""
    return AsyncMock()


class AsyncContextManagerMock:
    """Mock for async context managers"""
    def __init__(self, return_value=None):
        self._return_value = return_value

    async def __aenter__(self):
        return self._return_value

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass


@pytest.fixture
def async_context_manager():
    """Factory for async context manager mocks"""
    def _create(return_value=None):
        return AsyncContextManagerMock(return_value)
    return _create
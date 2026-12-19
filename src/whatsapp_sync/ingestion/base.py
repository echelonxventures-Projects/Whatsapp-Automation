"""
Base connector interface and result types
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional
from uuid import UUID


@dataclass
class ConnectorResult:
    """Result of a connector operation"""
    success: bool
    items_processed: int = 0
    items_created: int = 0
    items_updated: int = 0
    items_failed: int = 0
    error_message: Optional[str] = None
    error_details: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    
    def mark_completed(self) -> None:
        self.completed_at = datetime.now(timezone.utc)
    
    @property
    def duration_seconds(self) -> Optional[float]:
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None


@dataclass
class ParsedContact:
    """Parsed contact from source"""
    wa_id: str
    phone_normalized: Optional[str] = None
    phone_raw: Optional[str] = None
    name: Optional[str] = None
    push_name: Optional[str] = None
    contact_type: str = "unknown"
    profile_pic_url: Optional[str] = None
    about: Optional[str] = None
    is_business: bool = False
    source_data: dict = field(default_factory=dict)


@dataclass
class ParsedChat:
    """Parsed chat from source"""
    wa_id: str
    name: Optional[str] = None
    chat_type: str = "individual"
    description: Optional[str] = None
    profile_pic_url: Optional[str] = None
    is_archived: bool = False
    is_pinned: bool = False
    participants: list[ParsedContact] = field(default_factory=list)
    source_data: dict = field(default_factory=dict)


@dataclass
class ParsedMessage:
    """Parsed message from source"""
    wa_message_id: str
    wa_chat_id: str
    wa_sender_id: Optional[str] = None
    text: Optional[str] = None
    message_type: str = "text"
    direction: str = "inbound"
    timestamp: datetime
    media: Optional[dict] = None
    structured_content: dict = field(default_factory=dict)
    reactions: list = field(default_factory=list)
    is_from_me: bool = False
    is_forwarded: bool = False
    is_starred: bool = False
    is_system: bool = False
    reply_to_wa_id: Optional[str] = None
    edited_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    source_data: dict = field(default_factory=dict)


@dataclass
class ParsedMedia:
    """Parsed media from source"""
    wa_media_id: Optional[str] = None
    filename: Optional[str] = None
    mime_type: str = "application/octet-stream"
    media_type: str = "document"
    file_size: int = 0
    sha256_hash: str = ""
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None
    file_path: Optional[str] = None
    source_data: dict = field(default_factory=dict)


class BaseConnector(ABC):
    """Base class for all data source connectors"""
    
    def __init__(self, config: dict):
        self.config = config
        self._initialized = False
    
    @property
    @abstractmethod
    def connector_type(self) -> str:
        """Unique identifier for this connector type"""
        pass
    
    @property
    @abstractmethod
    def capabilities(self) -> list[str]:
        """List of capability identifiers this connector supports"""
        pass
    
    @property
    @abstractmethod
    def config_schema(self) -> dict:
        """JSON Schema for connector configuration"""
        pass
    
    async def initialize(self) -> None:
        """Initialize connector (auth, connections, etc.)"""
        self._initialized = True
    
    async def health_check(self) -> bool:
        """Check connector health"""
        return self._initialized
    
    @abstractmethod
    async def test_connection(self) -> ConnectorResult:
        """Test connection to source"""
        pass
    
    @abstractmethod
    async def discover_sources(self) -> AsyncGenerator[ParsedChat, None]:
        """Discover available chats/sources"""
        pass
    
    @abstractmethod
    async def fetch_messages(
        self,
        chat_wa_id: str,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        limit: Optional[int] = None,
    ) -> AsyncGenerator[tuple[ParsedMessage, Optional[ParsedMedia]], None]:
        """Fetch messages from a chat"""
        pass
    
    @abstractmethod
    async def fetch_media(self, media: ParsedMedia) -> Optional[bytes]:
        """Fetch media file content"""
        pass
    
    async def cleanup(self) -> None:
        """Cleanup resources"""
        pass

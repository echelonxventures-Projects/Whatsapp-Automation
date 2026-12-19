"""
Unit tests for WhatsApp export parser.
Tests parsing chat exports, edge cases, media detection, and message types.
"""

import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import ContactType, MessageDirection, MessageType
from whatsapp_sync.ingestion.base import ParsedChat, ParsedContact, ParsedMessage, ParsedMedia
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector


class TestWhatsAppExportConnector:
    """Test WhatsAppExportConnector class"""

    @pytest.fixture
    def connector_config(self, tmp_path: Path) -> dict:
        """Create connector config with temp directories"""
        export_path = tmp_path / "exports"
        media_path = tmp_path / "media"
        export_path.mkdir()
        media_path.mkdir()
        return {
            "export_path": str(export_path),
            "media_path": str(media_path),
            "encoding": "utf-8",
        }

    @pytest.fixture
    def connector(self, connector_config: dict) -> WhatsAppExportConnector:
        """Create connector instance"""
        return WhatsAppExportConnector(connector_config)

    @pytest.fixture
    def sample_export_content(self) -> str:
        """Sample WhatsApp export content"""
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

    def test_connector_properties(self, connector: WhatsAppExportConnector):
        """Test connector properties"""
        assert connector.connector_type == "whatsapp_export"
        assert "discover_chats" in connector.capabilities
        assert "fetch_messages" in connector.capabilities
        assert "parse_media" in connector.capabilities
        assert "parse_reactions" in connector.capabilities

    def test_config_schema(self, connector: WhatsAppExportConnector):
        """Test config schema"""
        schema = connector.config_schema
        assert schema["type"] == "object"
        assert "export_path" in schema["properties"]
        assert "media_path" in schema["properties"]
        assert "export_path" in schema["required"]

    @pytest.mark.asyncio
    async def test_test_connection_success(self, connector: WhatsAppExportConnector, sample_export_content: str):
        """Test connection test with valid export"""
        # Write sample export file
        export_file = Path(connector.export_path) / "Test Chat_chat.txt"
        export_file.write_text(sample_export_content)

        result = await connector.test_connection()
        assert result.success is True
        assert result.items_processed == 1
        assert "Test Chat_chat.txt" in result.metadata["export_files"]

    @pytest.mark.asyncio
    async def test_test_connection_no_export_path(self, connector: WhatsAppExportConnector):
        """Test connection test with non-existent export path"""
        connector.export_path = Path("/nonexistent/path")
        result = await connector.test_connection()
        assert result.success is False
        assert "does not exist" in result.error_message

    @pytest.mark.asyncio
    async def test_test_connection_no_files(self, connector: WhatsAppExportConnector):
        """Test connection test with empty export directory"""
        # Export path exists but no files
        result = await connector.test_connection()
        assert result.success is False
        assert "No export files found" in result.error_message

    @pytest.mark.asyncio
    async def test_discover_sources(self, connector: WhatsAppExportConnector, sample_export_content: str):
        """Test discovering chat sources"""
        export_file = Path(connector.export_path) / "Test Chat_chat.txt"
        export_file.write_text(sample_export_content)

        chats = []
        async for chat in connector.discover_sources():
            chats.append(chat)

        assert len(chats) == 1
        chat = chats[0]
        assert isinstance(chat, ParsedChat)
        assert chat.wa_id.endswith("@c.us") or chat.wa_id.endswith("@g.us")
        assert chat.name == "Test Chat"
        assert len(chat.participants) > 0

    @pytest.mark.asyncio
    async def test_discover_sources_multiple_files(self, connector: WhatsAppExportConnector):
        """Test discovering multiple chat files"""
        file1 = Path(connector.export_path) / "Chat One_chat.txt"
        file1.write_text("[12/25/2023, 10:30:00] Alice: Hello\n")
        file2 = Path(connector.export_path) / "Chat Two_chat.txt"
        file2.write_text("[12/25/2023, 10:30:00] Bob: Hi\n")

        chats = []
        async for chat in connector.discover_sources():
            chats.append(chat)

        assert len(chats) == 2

    @pytest.mark.asyncio
    async def test_parse_messages(self, connector: WhatsAppExportConnector, sample_export_content: str):
        """Test parsing messages from export"""
        export_file = Path(connector.export_path) / "Test Chat_chat.txt"
        export_file.write_text(sample_export_content)

        # First discover to populate cache
        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        media_files = []
        async for message, media in connector.fetch_messages(chat.wa_id):
            messages.append(message)
            if media:
                media_files.append(media)

        # Should have messages for each line in sample
        assert len(messages) >= 10

        # Check message types
        text_messages = [m for m in messages if m.message_type == MessageType.TEXT.value]
        assert len(text_messages) > 0

        # Check media message
        media_messages = [m for m in messages if m.message_type in (MessageType.IMAGE.value, MessageType.VIDEO.value, MessageType.AUDIO.value, MessageType.DOCUMENT.value)]
        assert len(media_messages) > 0

        # Check reaction message
        reaction_messages = [m for m in messages if m.message_type == MessageType.REACTION.value]
        assert len(reaction_messages) > 0

        # Check deleted message
        deleted_messages = [m for m in messages if m.message_type == MessageType.SYSTEM.value and m.structured_content.get("action") == "deleted"]
        assert len(deleted_messages) > 0

        # Check edited message
        edited_messages = [m for m in messages if m.message_type == MessageType.SYSTEM.value and m.structured_content.get("action") == "edited"]
        assert len(edited_messages) > 0

    @pytest.mark.asyncio
    async def test_parse_system_messages(self, connector: WhatsAppExportConnector):
        """Test parsing system messages"""
        content = """[12/25/2023, 10:30:00] System: John added Jane
[12/25/2023, 10:31:00] System: You changed the group description
[12/25/2023, 10:32:00] System: Messages to this group are now secured with end-to-end encryption
"""
        export_file = Path(connector.export_path) / "Group Chat_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        # All should be system messages
        for msg in messages:
            assert msg.message_type == MessageType.SYSTEM.value
            assert msg.is_from_me is False

    @pytest.mark.asyncio
    async def test_parse_multiline_messages(self, connector: WhatsAppExportConnector):
        """Test parsing multiline messages"""
        content = """[12/25/2023, 10:30:00 AM] John Doe: This is a long message
that spans multiple lines
and has several paragraphs.

[12/25/2023, 10:31:15 AM] Jane Smith: Another message
with multiple lines
"""
        export_file = Path(connector.export_path) / "Multiline_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        assert len(messages) == 2
        assert "spans multiple lines" in messages[0].text
        assert "several paragraphs" in messages[0].text
        assert "with multiple lines" in messages[1].text

    @pytest.mark.asyncio
    async def test_detect_message_type_text(self, connector: WhatsAppExportConnector):
        """Test detecting TEXT message type"""
        msg_type, structured = connector._detect_message_type("Hello world")
        assert msg_type == MessageType.TEXT
        assert structured == {}

    @pytest.mark.asyncio
    async def test_detect_message_type_image(self, connector: WhatsAppExportConnector):
        """Test detecting IMAGE message type"""
        msg_type, structured = connector._detect_message_type("<attached: photo.jpg>")
        assert msg_type == MessageType.IMAGE
        assert structured["filename"] == "photo.jpg"

    @pytest.mark.asyncio
    async def test_detect_message_type_video(self, connector: WhatsAppExportConnector):
        """Test detecting VIDEO message type"""
        msg_type, structured = connector._detect_message_type("<attached: video.mp4>")
        assert msg_type == MessageType.VIDEO
        assert structured["filename"] == "video.mp4"

    @pytest.mark.asyncio
    async def test_detect_message_type_audio(self, connector: WhatsAppExportConnector):
        """Test detecting AUDIO message type"""
        msg_type, structured = connector._detect_message_type("<attached: voice.opus>")
        assert msg_type == MessageType.AUDIO
        assert structured["filename"] == "voice.opus"

    @pytest.mark.asyncio
    async def test_detect_message_type_document(self, connector: WhatsAppExportConnector):
        """Test detecting DOCUMENT message type"""
        msg_type, structured = connector._detect_message_type("<attached: document.pdf>")
        assert msg_type == MessageType.DOCUMENT
        assert structured["filename"] == "document.pdf"

    @pytest.mark.asyncio
    async def test_detect_message_type_media_omitted(self, connector: WhatsAppExportConnector):
        """Test detecting media omitted"""
        msg_type, structured = connector._detect_message_type("<Media omitted>")
        assert msg_type == MessageType.UNKNOWN
        assert structured == {}

    @pytest.mark.asyncio
    async def test_detect_message_type_reaction(self, connector: WhatsAppExportConnector):
        """Test detecting REACTION message type"""
        msg_type, structured = connector._detect_message_type('reacted "👍" to your message')
        assert msg_type == MessageType.REACTION
        assert structured["emoji"] == "👍"
        assert structured["target_message"] == "your"

        msg_type, structured = connector._detect_message_type('reacted "❤️" to "Hello" message')
        assert msg_type == MessageType.REACTION
        assert structured["emoji"] == "❤️"
        assert structured["target_message"] == "Hello"

    @pytest.mark.asyncio
    async def test_detect_message_type_deleted(self, connector: WhatsAppExportConnector):
        """Test detecting deleted message"""
        msg_type, structured = connector._detect_message_type("This message was deleted")
        assert msg_type == MessageType.SYSTEM
        assert structured["action"] == "deleted"

        msg_type, structured = connector._detect_message_type("THIS MESSAGE WAS DELETED")
        assert msg_type == MessageType.SYSTEM

    @pytest.mark.asyncio
    async def test_detect_message_type_edited(self, connector: WhatsAppExportConnector):
        """Test detecting edited message"""
        msg_type, structured = connector._detect_message_type("<This message was edited>")
        assert msg_type == MessageType.SYSTEM
        assert structured["action"] == "edited"

    @pytest.mark.asyncio
    async def test_detect_message_type_location(self, connector: WhatsAppExportConnector):
        """Test detecting LOCATION message type"""
        msg_type, structured = connector._detect_message_type("https://maps.google.com/?q=Location")
        assert msg_type == MessageType.LOCATION
        assert "url" in structured

    @pytest.mark.asyncio
    async def test_detect_message_type_contact(self, connector: WhatsAppExportConnector):
        """Test detecting CONTACT message type"""
        msg_type, structured = connector._detect_message_type("Contact card: John Doe")
        assert msg_type == MessageType.CONTACT
        assert "vcard" in structured

    @pytest.mark.asyncio
    async def test_detect_message_type_poll(self, connector: WhatsAppExportConnector):
        """Test detecting POLL message type"""
        msg_type, structured = connector._detect_message_type("POLL: What to eat? Options: Pizza, Burger")
        assert msg_type == MessageType.POLL
        assert "content" in structured

    @pytest.mark.asyncio
    async def test_parse_timestamp_formats(self, connector: WhatsAppExportConnector):
        """Test parsing various timestamp formats"""
        # DD/MM/YYYY, HH:MM:SS
        dt = connector._parse_timestamp("25/12/2023", "10:30:00")
        assert dt.year == 2023
        assert dt.month == 12
        assert dt.day == 25
        assert dt.hour == 10
        assert dt.minute == 30

        # DD/MM/YY, HH:MM:SS
        dt = connector._parse_timestamp("25/12/23", "10:30:00")
        assert dt.year == 2023

        # DD/MM/YYYY, HH:MM:SS AM/PM
        dt = connector._parse_timestamp("25/12/2023", "10:30:00 AM")
        assert dt.hour == 10

        dt = connector._parse_timestamp("25/12/2023", "10:30:00 PM")
        assert dt.hour == 22

        dt = connector._parse_timestamp("25/12/2023", "12:30:00 AM")
        assert dt.hour == 0

        dt = connector._parse_timestamp("25/12/2023", "12:30:00 PM")
        assert dt.hour == 12

    @pytest.mark.asyncio
    async def test_create_media_record(self, connector: WhatsAppExportConnector, tmp_path: Path):
        """Test creating media record from file"""
        media_dir = Path(connector.media_path)
        media_file = media_dir / "test.jpg"
        media_file.write_bytes(b"fake image data")

        media = await connector._create_media_record("test", "chat@c.us")

        assert media is not None
        assert isinstance(media, ParsedMedia)
        assert media.filename == "test.jpg"
        assert media.mime_type == "image/jpeg"
        assert media.media_type == MessageType.IMAGE.value
        assert media.file_size > 0
        assert media.sha256_hash is not None
        assert len(media.sha256_hash) == 64

    @pytest.mark.asyncio
    async def test_create_media_record_not_found(self, connector: WhatsAppExportConnector):
        """Test creating media record when file not found"""
        media = await connector._create_media_record("nonexistent", "chat@c.us")
        assert media is None

    @pytest.mark.asyncio
    async def test_fetch_media(self, connector: WhatsAppExportConnector, tmp_path: Path):
        """Test fetching media file"""
        media_dir = Path(connector.media_path)
        media_file = media_dir / "test.jpg"
        test_data = b"fake image data"
        media_file.write_bytes(test_data)

        # Create a parsed media record
        parsed_media = ParsedMedia(
            wa_media_id="media123",
            filename="test.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE.value,
            file_size=len(test_data),
            sha256_hash="abc123",
            file_path="test.jpg",
        )

        data = await connector.fetch_media(parsed_media)
        assert data == test_data

    @pytest.mark.asyncio
    async def test_fetch_media_by_hash(self, connector: WhatsAppExportConnector, tmp_path: Path):
        """Test fetching media by hash when path doesn't match"""
        import hashlib

        media_dir = Path(connector.media_path)
        media_file = media_dir / "different_name.jpg"
        test_data = b"fake image data"
        media_file.write_bytes(test_data)

        # Calculate actual hash
        sha256_hash = hashlib.sha256(test_data).hexdigest()

        parsed_media = ParsedMedia(
            wa_media_id="media123",
            filename="original_name.jpg",
            mime_type="image/jpeg",
            media_type=MessageType.IMAGE.value,
            file_size=len(test_data),
            sha256_hash=sha256_hash,
            file_path="original_name.jpg",  # Wrong path
        )

        data = await connector.fetch_media(parsed_media)
        assert data == test_data


class TestRegexPatterns:
    """Test regex patterns used in parser"""

    def test_msg_pattern(self, connector: WhatsAppExportConnector):
        """Test message pattern matching"""
        test_cases = [
            "[12/25/2023, 10:30:00 AM] John Doe: Hello",
            "[12/25/2023, 10:30:00] Jane: Hi there",
            "[25/12/23, 10:30:00] Alice: Message",
            "[1/1/2024, 1:05:06 PM] Bob: Test",
        ]

        for line in test_cases:
            match = connector.MSG_PATTERN.match(line)
            assert match is not None, f"Failed to match: {line}"
            date_str, time_str, sender, text = match.groups()
            assert date_str is not None
            assert time_str is not None
            assert sender is not None
            assert text is not None

    def test_system_pattern(self, connector: WhatsAppExportConnector):
        """Test system message pattern"""
        test_cases = [
            "[12/25/2023, 10:30:00] System: John added Jane",
            "[12/25/2023, 10:30:00] You changed the group description",
            "[25/12/23, 10:30:00] Messages are now secured",
        ]

        for line in test_cases:
            match = connector.SYSTEM_PATTERN.match(line)
            assert match is not None, f"Failed to match: {line}"
            date_str, time_str, text = match.groups()
            assert date_str is not None
            assert time_str is not None
            assert text is not None

    def test_media_pattern(self, connector: WhatsAppExportConnector):
        """Test media pattern"""
        test_cases = [
            ("<attached: photo.jpg>", "photo.jpg"),
            ("<attached: video.mp4>", "video.mp4"),
            ("<attached: document.pdf>", "document.pdf"),
            ("<Media omitted>", None),
        ]

        for text, expected_filename in test_cases:
            match = connector.MEDIA_PATTERN.match(text)
            assert match is not None, f"Failed to match: {text}"
            if expected_filename:
                assert match.group(1) == expected_filename
            else:
                assert match.group(1) is None

    def test_reaction_pattern(self, connector: WhatsAppExportConnector):
        """Test reaction pattern"""
        test_cases = [
            ('reacted "👍" to your message', "👍", "your"),
            ('reacted "❤️" to "Hello" message', "❤️", "Hello"),
        ]

        for text, expected_emoji, expected_target in test_cases:
            match = connector.REACTION_PATTERN.search(text)
            assert match is not None, f"Failed to match: {text}"
            assert match.group(1) == expected_emoji
            assert match.group(2) == expected_target


class TestEdgeCases:
    """Test edge cases in parsing"""

    @pytest.mark.asyncio
    async def test_empty_export_file(self, connector: WhatsAppExportConnector):
        """Test parsing empty export file"""
        export_file = Path(connector.export_path) / "Empty_chat.txt"
        export_file.write_text("")

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        assert len(messages) == 0

    @pytest.mark.asyncio
    async def test_export_with_only_system_messages(self, connector: WhatsAppExportConnector):
        """Test export with only system messages"""
        content = """[12/25/2023, 10:30:00] System: Group created
[12/25/2023, 10:31:00] System: You changed the group description
"""
        export_file = Path(connector.export_path) / "System_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        assert len(messages) == 2
        for msg in messages:
            assert msg.message_type == MessageType.SYSTEM.value

    @pytest.mark.asyncio
    async def test_export_with_emoji_names(self, connector: WhatsAppExportConnector):
        """Test contacts with emoji in names"""
        content = """[12/25/2023, 10:30:00] John 😀: Hello
[12/25/2023, 10:31:00] Jane 👋: Hi
"""
        export_file = Path(connector.export_path) / "Emoji_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        assert len(messages) == 2

    @pytest.mark.asyncio
    async def test_export_special_characters_in_message(self, connector: WhatsAppExportConnector):
        """Test messages with special characters"""
        content = """[12/25/2023, 10:30:00] John: Hello @Jane #tag $100 & more!
[12/25/2023, 10:31:00] Jane: Unicode: 你好 🌍 \u200e\u200f
"""
        export_file = Path(connector.export_path) / "Special_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            messages.append(message)

        assert len(messages) == 2
        assert "@Jane" in messages[0].text
        assert "你好" in messages[1].text

    @pytest.mark.asyncio
    async def test_incremental_sync_since_parameter(self, connector: WhatsAppExportConnector, sample_export_content: str):
        """Test incremental sync with since parameter"""
        export_file = Path(connector.export_path) / "Test_chat.txt"
        export_file.write_text(sample_export_content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        # Get all messages first
        all_messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id):
            all_messages.append(message)

        # Get messages since halfway through
        since_time = all_messages[len(all_messages) // 2].timestamp
        recent_messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id, since=since_time):
            recent_messages.append(message)

        assert len(recent_messages) < len(all_messages)
        for msg in recent_messages:
            assert msg.timestamp >= since_time

    @pytest.mark.asyncio
    async def test_limit_parameter(self, connector: WhatsAppExportConnector, sample_export_content: str):
        """Test limit parameter"""
        export_file = Path(connector.export_path) / "Test_chat.txt"
        export_file.write_text(sample_export_content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        messages = []
        async for message, _ in connector.fetch_messages(chat.wa_id, limit=3):
            messages.append(message)

        assert len(messages) == 3


class TestChatDetection:
    """Test chat type detection"""

    @pytest.mark.asyncio
    async def test_individual_chat_detection(self, connector: WhatsAppExportConnector):
        """Test individual chat detection (2 participants)"""
        content = """[12/25/2023, 10:30:00] Alice: Hello
[12/25/2023, 10:31:00] Bob: Hi
"""
        export_file = Path(connector.export_path) / "Individual_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        assert chat.chat_type == ContactType.INDIVIDUAL.value

    @pytest.mark.asyncio
    async def test_group_chat_detection(self, connector: WhatsAppExportConnector):
        """Test group chat detection (3+ participants)"""
        content = """[12/25/2023, 10:30:00] Alice: Hello
[12/25/2023, 10:31:00] Bob: Hi
[12/25/2023, 10:32:00] Charlie: Hey
"""
        export_file = Path(connector.export_path) / "Group_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        assert chat.chat_type == ContactType.GROUP.value

    @pytest.mark.asyncio
    async def test_g_us_chat_detection(self, connector: WhatsAppExportConnector):
        """Test @g.us chat ID indicates group"""
        content = """[12/25/2023, 10:30:00] Alice: Hello
"""
        export_file = Path(connector.export_path) / "123456@g.us_chat.txt"
        export_file.write_text(content)

        chat = None
        async for c in connector.discover_sources():
            chat = c

        assert chat.wa_id.endswith("@g.us")
        assert chat.chat_type == ContactType.GROUP.value
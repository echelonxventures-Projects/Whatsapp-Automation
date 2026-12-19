"""
Unit tests for encryption module.
Tests encrypt/decrypt, field encryption, and edge cases.
"""

import base64
import os
from unittest.mock import patch

import pytest

from whatsapp_sync.config import TestSettings
from whatsapp_sync.security.encryption import (
    EncryptionManager,
    PII_FIELDS,
    decrypt_field,
    encrypt_field,
    get_encryption_manager,
)


class TestEncryptionManager:
    """Test EncryptionManager class"""

    @pytest.fixture
    def encryption_manager(self, test_settings: TestSettings) -> EncryptionManager:
        """Create encryption manager with test settings"""
        return EncryptionManager(test_settings)

    def test_encrypt_decrypt_roundtrip(self, encryption_manager: EncryptionManager):
        """Test basic encrypt/decrypt roundtrip"""
        plaintext = "Hello, World! This is a test message."
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_empty_string(self, encryption_manager: EncryptionManager):
        """Test encrypting empty string"""
        ciphertext = encryption_manager.encrypt("")
        assert ciphertext == ""
        decrypted = encryption_manager.decrypt("")
        assert decrypted == ""

    def test_encrypt_none_returns_empty(self, encryption_manager: EncryptionManager):
        """Test encrypting None returns empty string"""
        ciphertext = encryption_manager.encrypt(None)
        assert ciphertext == ""

    def test_decrypt_none_returns_empty(self, encryption_manager: EncryptionManager):
        """Test decrypting None returns empty string"""
        decrypted = encryption_manager.decrypt(None)
        assert decrypted == ""

    def test_encrypt_unicode(self, encryption_manager: EncryptionManager):
        """Test encrypting Unicode text"""
        plaintext = "Hello 世界 🌍 émojis: 👍🎉🚀"
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_long_text(self, encryption_manager: EncryptionManager):
        """Test encrypting long text"""
        plaintext = "A" * 10000
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_special_characters(self, encryption_manager: EncryptionManager):
        """Test encrypting special characters"""
        plaintext = "!@#$%^&*()_+-=[]{}|;':\",./<>?`~\\n\\t\\r"
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_different_ciphertext_each_time(self, encryption_manager: EncryptionManager):
        """Test that same plaintext produces different ciphertext each time"""
        plaintext = "Test message"
        ciphertext1 = encryption_manager.encrypt(plaintext)
        ciphertext2 = encryption_manager.encrypt(plaintext)
        assert ciphertext1 != ciphertext2  # Different nonces
        assert encryption_manager.decrypt(ciphertext1) == plaintext
        assert encryption_manager.decrypt(ciphertext2) == plaintext

    def test_decrypt_invalid_base64(self, encryption_manager: EncryptionManager):
        """Test decrypting invalid base64 returns original"""
        invalid_b64 = "not-valid-base64!@#"
        result = encryption_manager.decrypt(invalid_b64)
        assert result == invalid_b64

    def test_decrypt_too_short(self, encryption_manager: EncryptionManager):
        """Test decrypting too short ciphertext"""
        short = base64.b64encode(b"short").decode()
        result = encryption_manager.decrypt(short)
        assert result == short

    def test_decrypt_corrupted_ciphertext(self, encryption_manager: EncryptionManager):
        """Test decrypting corrupted ciphertext"""
        plaintext = "Test message"
        ciphertext = encryption_manager.encrypt(plaintext)
        # Corrupt the ciphertext
        corrupted = ciphertext[:-1] + ("A" if ciphertext[-1] != "A" else "B")
        result = encryption_manager.decrypt(corrupted)
        # Should return original ciphertext on decryption failure
        assert result == corrupted

    def test_key_derivation_from_hex(self, test_settings: TestSettings):
        """Test key derivation from hex encoded key"""
        test_settings.encryption_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        manager = EncryptionManager(test_settings)
        plaintext = "Test"
        ciphertext = manager.encrypt(plaintext)
        assert manager.decrypt(ciphertext) == plaintext

    def test_key_derivation_from_base64(self, test_settings: TestSettings):
        """Test key derivation from base64 encoded key"""
        key_bytes = os.urandom(32)
        test_settings.encryption_key = base64.b64encode(key_bytes).decode()
        manager = EncryptionManager(test_settings)
        plaintext = "Test"
        ciphertext = manager.encrypt(plaintext)
        assert manager.decrypt(ciphertext) == plaintext

    def test_key_derivation_from_password(self, test_settings: TestSettings):
        """Test key derivation from password"""
        test_settings.encryption_key = "my-password"
        manager = EncryptionManager(test_settings)
        plaintext = "Test"
        ciphertext = manager.encrypt(plaintext)
        assert manager.decrypt(ciphertext) == plaintext

    def test_missing_encryption_key_raises(self, test_settings: TestSettings):
        """Test missing encryption key raises error"""
        test_settings.encryption_key = ""
        manager = EncryptionManager(test_settings)
        with pytest.raises(ValueError, match="ENCRYPTION_KEY not configured"):
            _ = manager.key


class TestFieldEncryption:
    """Test field-level encryption utilities"""

    def test_encrypt_dict(self, encryption_manager: EncryptionManager):
        """Test encrypting specific fields in a dictionary"""
        data = {
            "name": "John Doe",
            "phone": "+15551234567",
            "email": "john@example.com",
            "public_field": "visible",
        }
        fields_to_encrypt = ["name", "phone", "email"]

        encrypted = encryption_manager.encrypt_dict(data, fields_to_encrypt)

        assert encrypted["public_field"] == "visible"
        assert encrypted["name"] != "John Doe"
        assert encrypted["phone"] != "+15551234567"
        assert encrypted["email"] != "john@example.com"

        # Verify decrypt works
        decrypted = encryption_manager.decrypt_dict(encrypted, fields_to_encrypt)
        assert decrypted == data

    def test_encrypt_dict_none_values(self, encryption_manager: EncryptionManager):
        """Test encrypting dict with None values"""
        data = {
            "name": "John",
            "phone": None,
            "email": "john@example.com",
        }
        encrypted = encryption_manager.encrypt_dict(data, ["name", "phone", "email"])
        assert encrypted["phone"] is None
        assert encrypted["name"] != "John"
        decrypted = encryption_manager.decrypt_dict(encrypted, ["name", "phone", "email"])
        assert decrypted == data

    def test_encrypt_dict_missing_fields(self, encryption_manager: EncryptionManager):
        """Test encrypting dict with missing fields"""
        data = {"name": "John"}
        encrypted = encryption_manager.encrypt_dict(data, ["name", "phone", "email"])
        assert encrypted["name"] != "John"
        assert "phone" not in encrypted
        assert "email" not in encrypted

    def test_decrypt_dict_missing_fields(self, encryption_manager: EncryptionManager):
        """Test decrypting dict with missing fields"""
        data = {"name": "encrypted_name"}
        decrypted = encryption_manager.decrypt_dict(data, ["name", "phone", "email"])
        assert decrypted["name"] == "encrypted_name"  # Not actually encrypted, returns as-is

    def test_convenience_functions(self, test_settings: TestSettings):
        """Test encrypt_field and decrypt_field convenience functions"""
        with patch("whatsapp_sync.security.encryption.get_encryption_manager") as mock_get:
            mock_manager = EncryptionManager(test_settings)
            mock_get.return_value = mock_manager

            plaintext = "Test secret"
            encrypted = encrypt_field(plaintext)
            decrypted = decrypt_field(encrypted)
            assert decrypted == plaintext


class TestPIIFields:
    """Test PII field constants"""

    def test_pii_fields_list(self):
        """Test PII_FIELDS contains expected fields"""
        expected_fields = [
            "phone_normalized",
            "phone_raw",
            "email",
            "name",
            "push_name",
            "profile_pic_url",
            "about",
            "text",
            "filename",
            "download_url",
            "ip_address",
            "user_agent",
        ]
        for field in expected_fields:
            assert field in PII_FIELDS

    def test_pii_fields_are_strings(self):
        """Test all PII fields are strings"""
        for field in PII_FIELDS:
            assert isinstance(field, str)


class TestEncryptionManagerSingleton:
    """Test encryption manager singleton behavior"""

    def test_get_encryption_manager_returns_same_instance(self, test_settings: TestSettings):
        """Test get_encryption_manager returns cached instance"""
        with patch("whatsapp_sync.security.encryption.get_settings", return_value=test_settings):
            # Reset singleton
            import whatsapp_sync.security.encryption
            whatsapp_sync.security.encryption._encryption_manager = None

            m1 = get_encryption_manager()
            m2 = get_encryption_manager()
            assert m1 is m2

    def test_global_instance_reset(self, test_settings: TestSettings):
        """Test global instance can be reset"""
        import whatsapp_sync.security.encryption
        whatsapp_sync.security.encryption._encryption_manager = EncryptionManager(test_settings)
        old_instance = whatsapp_sync.security.encryption._encryption_manager

        whatsapp_sync.security.encryption._encryption_manager = None
        new_instance = get_encryption_manager()
        assert new_instance is not old_instance


class TestAESGCMProperties:
    """Test AES-GCM specific properties"""

    def test_nonce_length(self, encryption_manager: EncryptionManager):
        """Test that nonce is 12 bytes"""
        plaintext = "Test"
        ciphertext = encryption_manager.encrypt(plaintext)
        combined = base64.b64decode(ciphertext)
        assert len(combined) >= 12  # At least nonce
        nonce = combined[:12]
        assert len(nonce) == 12

    def test_ciphertext_includes_tag(self, encryption_manager: EncryptionManager):
        """Test that ciphertext includes GCM auth tag"""
        plaintext = "Test"
        ciphertext = encryption_manager.encrypt(plaintext)
        combined = base64.b64decode(ciphertext)
        # nonce (12) + ciphertext + tag (16)
        assert len(combined) >= 12 + 16

    def test_different_keys_produce_different_ciphertext(self, test_settings: TestSettings):
        """Test different keys produce different ciphertext"""
        test_settings.encryption_key = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        manager1 = EncryptionManager(test_settings)

        test_settings.encryption_key = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"
        manager2 = EncryptionManager(test_settings)

        plaintext = "Test"
        ct1 = manager1.encrypt(plaintext)
        ct2 = manager2.encrypt(plaintext)
        assert ct1 != ct2


class TestEdgeCases:
    """Test edge cases and error conditions"""

    def test_encrypt_very_long_string(self, encryption_manager: EncryptionManager):
        """Test encrypting very long string (1MB)"""
        plaintext = "X" * (1024 * 1024)
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_binary_data_as_string(self, encryption_manager: EncryptionManager):
        """Test encrypting binary data encoded as string"""
        import base64
        binary = os.urandom(1000)
        encoded = base64.b64encode(binary).decode()
        ciphertext = encryption_manager.encrypt(encoded)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert base64.b64decode(decrypted) == binary

    def test_concurrent_encrypt_decrypt(self, encryption_manager: EncryptionManager):
        """Test concurrent encrypt/decrypt operations"""
        import asyncio

        async def encrypt_decrypt(text):
            return encryption_manager.decrypt(encryption_manager.encrypt(text))

        async def run_concurrent():
            tasks = [encrypt_decrypt(f"Message {i}") for i in range(100)]
            results = await asyncio.gather(*tasks)
            return results

        results = asyncio.run(run_concurrent())
        assert len(results) == 100
        for i, result in enumerate(results):
            assert result == f"Message {i}"

    def test_encrypt_decrypt_with_newlines(self, encryption_manager: EncryptionManager):
        """Test encrypt/decrypt with newlines and special whitespace"""
        plaintext = "Line 1\nLine 2\r\nLine 3\tTabbed"
        ciphertext = encryption_manager.encrypt(plaintext)
        decrypted = encryption_manager.decrypt(ciphertext)
        assert decrypted == plaintext
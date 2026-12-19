"""
Field-level encryption using AES-256-GCM
"""

import base64
import os
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from whatsapp_sync.config import get_settings


class EncryptionManager:
    """Manages field-level encryption for PII data"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._key: Optional[bytes] = None
        self._aesgcm: Optional[AESGCM] = None
    
    @property
    def key(self) -> bytes:
        if self._key is None:
            self._key = self._derive_key()
        return self._key
    
    @property
    def aesgcm(self) -> AESGCM:
        if self._aesgcm is None:
            self._aesgcm = AESGCM(self.key)
        return self._aesgcm
    
    def _derive_key(self) -> bytes:
        """Derive encryption key from settings"""
        key_hex = self.settings.encryption_key
        if not key_hex:
            raise ValueError("ENCRYPTION_KEY not configured")
        
        # If key is hex encoded
        try:
            return bytes.fromhex(key_hex)
        except ValueError:
            # If key is base64 encoded
            try:
                return base64.b64decode(key_hex)
            except Exception:
                # Derive from password
                salt = b"whatsapp-automation-salt"  # In production, use random salt per field
                kdf = Scrypt(salt=salt, length=32, n=2**14, r=8, p=1)
                return kdf.derive(key_hex.encode())
    
    def encrypt(self, plaintext: str) -> str:
        """Encrypt plaintext string, return base64 encoded ciphertext"""
        if not plaintext:
            return ""
        
        # Generate random nonce (12 bytes for AES-GCM)
        nonce = os.urandom(12)
        
        # Encrypt
        ciphertext = self.aesgcm.encrypt(nonce, plaintext.encode(), None)
        
        # Combine nonce + ciphertext and base64 encode
        combined = nonce + ciphertext
        return base64.b64encode(combined).decode()
    
    def decrypt(self, ciphertext_b64: str) -> str:
        """Decrypt base64 encoded ciphertext"""
        if not ciphertext_b64:
            return ""
        
        try:
            combined = base64.b64decode(ciphertext_b64)
        except Exception:
            # Might be unencrypted legacy data
            return ciphertext_b64
        
        if len(combined) < 12:
            # Too short to contain nonce
            return ciphertext_b64
        
        nonce = combined[:12]
        ciphertext = combined[12:]
        
        try:
            plaintext = self.aesgcm.decrypt(nonce, ciphertext, None)
            return plaintext.decode()
        except Exception:
            # Decryption failed, might be unencrypted
            return ciphertext_b64
    
    def encrypt_dict(self, data: dict, fields: list[str]) -> dict:
        """Encrypt specific fields in a dictionary"""
        result = data.copy()
        for field in fields:
            if field in result and result[field] is not None:
                result[field] = self.encrypt(str(result[field]))
        return result
    
    def decrypt_dict(self, data: dict, fields: list[str]) -> dict:
        """Decrypt specific fields in a dictionary"""
        result = data.copy()
        for field in fields:
            if field in result and result[field] is not None:
                result[field] = self.decrypt(str(result[field]))
        return result


# PII fields that should be encrypted
PII_FIELDS = [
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


# Global instance
_encryption_manager: Optional[EncryptionManager] = None


def get_encryption_manager() -> EncryptionManager:
    """Get global encryption manager instance"""
    global _encryption_manager
    if _encryption_manager is None:
        _encryption_manager = EncryptionManager()
    return _encryption_manager


def encrypt_field(value: str) -> str:
    """Convenience function to encrypt a single field"""
    return get_encryption_manager().encrypt(value)


def decrypt_field(value: str) -> str:
    """Convenience function to decrypt a single field"""
    return get_encryption_manager().decrypt(value)

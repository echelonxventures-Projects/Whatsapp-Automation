"""
Object storage abstraction for media files
Supports S3-compatible (MinIO, AWS S3) and local filesystem
"""

import hashlib
import mimetypes
import os
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO, Optional
from urllib.parse import urljoin

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from whatsapp_sync.config import get_settings


class ObjectStorage(ABC):
    """Abstract base class for object storage"""
    
    @abstractmethod
    async def put_object(
        self,
        key: str,
        data: BinaryIO,
        content_type: str,
        metadata: Optional[dict] = None,
    ) -> str:
        """Upload object and return storage path"""
        pass
    
    @abstractmethod
    async def get_object(self, key: str) -> Optional[bytes]:
        """Download object as bytes"""
        pass
    
    @abstractmethod
    async def get_object_stream(self, key: str) -> Optional[BinaryIO]:
        """Get object as stream"""
        pass
    
    @abstractmethod
    async def delete_object(self, key: str) -> bool:
        """Delete object"""
        pass
    
    @abstractmethod
    async def object_exists(self, key: str) -> bool:
        """Check if object exists"""
        pass
    
    @abstractmethod
    async def get_presigned_url(
        self,
        key: str,
        expiration: int = 3600,
        method: str = "GET",
    ) -> Optional[str]:
        """Generate presigned URL for object access"""
        pass
    
    @abstractmethod
    async def get_object_metadata(self, key: str) -> Optional[dict]:
        """Get object metadata"""
        pass


class S3Storage(ObjectStorage):
    """S3-compatible storage (MinIO, AWS S3, etc.)"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._client = None
    
    @property
    def client(self):
        if self._client is None:
            self._client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
                use_ssl=self.settings.s3_use_ssl,
                config=Config(
                    signature_version="s3v4",
                    retries={"max_attempts": 3, "mode": "adaptive"},
                ),
            )
        return self._client
    
    async def put_object(
        self,
        key: str,
        data: BinaryIO,
        content_type: str,
        metadata: Optional[dict] = None,
    ) -> str:
        extra_args = {"ContentType": content_type}
        if metadata:
            extra_args["Metadata"] = {k: str(v) for k, v in metadata.items()}
        
        # Ensure bucket exists
        try:
            self.client.head_bucket(Bucket=self.settings.s3_bucket)
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                self.client.create_bucket(Bucket=self.settings.s3_bucket)
            else:
                raise
        
        self.client.upload_fileobj(data, self.settings.s3_bucket, key, ExtraArgs=extra_args)
        return f"s3://{self.settings.s3_bucket}/{key}"
    
    async def get_object(self, key: str) -> Optional[bytes]:
        try:
            response = self.client.get_object(Bucket=self.settings.s3_bucket, Key=key)
            return response["Body"].read()
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                return None
            raise
    
    async def get_object_stream(self, key: str) -> Optional[BinaryIO]:
        try:
            response = self.client.get_object(Bucket=self.settings.s3_bucket, Key=key)
            return response["Body"]
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                return None
            raise
    
    async def delete_object(self, key: str) -> bool:
        try:
            self.client.delete_object(Bucket=self.settings.s3_bucket, Key=key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                return False
            raise
    
    async def object_exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.settings.s3_bucket, Key=key)
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                return False
            raise
    
    async def get_presigned_url(
        self,
        key: str,
        expiration: int = 3600,
        method: str = "GET",
    ) -> Optional[str]:
        try:
            if method == "GET":
                url = self.client.generate_presigned_url(
                    "get_object",
                    Params={"Bucket": self.settings.s3_bucket, "Key": key},
                    ExpiresIn=expiration,
                )
            elif method == "PUT":
                url = self.client.generate_presigned_url(
                    "put_object",
                    Params={"Bucket": self.settings.s3_bucket, "Key": key},
                    ExpiresIn=expiration,
                )
            else:
                raise ValueError(f"Unsupported method: {method}")
            return url
        except ClientError:
            return None
    
    async def get_object_metadata(self, key: str) -> Optional[dict]:
        try:
            response = self.client.head_object(Bucket=self.settings.s3_bucket, Key=key)
            return {
                "content_type": response.get("ContentType"),
                "content_length": response.get("ContentLength"),
                "last_modified": response.get("LastModified"),
                "etag": response.get("ETag", "").strip('"'),
                "metadata": response.get("Metadata", {}),
            }
        except ClientError as e:
            if e.response["Error"]["Code"] == "404":
                return None
            raise


class LocalStorage(ObjectStorage):
    """Local filesystem storage (development only)"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self.base_path = Path(self.settings.storage_local_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
    
    def _get_full_path(self, key: str) -> Path:
        return self.base_path / key
    
    async def put_object(
        self,
        key: str,
        data: BinaryIO,
        content_type: str,
        metadata: Optional[dict] = None,
    ) -> str:
        full_path = self._get_full_path(key)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(full_path, "wb") as f:
            f.write(data.read())
        
        # Store metadata as sidecar file
        if metadata:
            meta_path = full_path.with_suffix(full_path.suffix + ".meta")
            import json
            with open(meta_path, "w") as f:
                json.dump({"content_type": content_type, **metadata}, f)
        
        return str(full_path)
    
    async def get_object(self, key: str) -> Optional[bytes]:
        full_path = self._get_full_path(key)
        if not full_path.exists():
            return None
        with open(full_path, "rb") as f:
            return f.read()
    
    async def get_object_stream(self, key: str) -> Optional[BinaryIO]:
        full_path = self._get_full_path(key)
        if not full_path.exists():
            return None
        return open(full_path, "rb")
    
    async def delete_object(self, key: str) -> bool:
        full_path = self._get_full_path(key)
        if not full_path.exists():
            return False
        full_path.unlink()
        
        # Delete metadata file
        meta_path = full_path.with_suffix(full_path.suffix + ".meta")
        if meta_path.exists():
            meta_path.unlink()
        return True
    
    async def object_exists(self, key: str) -> bool:
        return self._get_full_path(key).exists()
    
    async def get_presigned_url(
        self,
        key: str,
        expiration: int = 3600,
        method: str = "GET",
    ) -> Optional[str]:
        # Local storage doesn't support presigned URLs
        # Return file:// URL for development
        full_path = self._get_full_path(key)
        if full_path.exists():
            return full_path.as_uri()
        return None
    
    async def get_object_metadata(self, key: str) -> Optional[dict]:
        full_path = self._get_full_path(key)
        if not full_path.exists():
            return None
        
        stat = full_path.stat()
        meta_path = full_path.with_suffix(full_path.suffix + ".meta")
        metadata = {}
        if meta_path.exists():
            import json
            with open(meta_path, "r") as f:
                metadata = json.load(f)
        
        return {
            "content_type": metadata.get("content_type", mimetypes.guess_type(key)[0]),
            "content_length": stat.st_size,
            "last_modified": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
            "etag": hashlib.md5(str(stat.st_mtime).encode()).hexdigest(),
            "metadata": {k: v for k, v in metadata.items() if k != "content_type"},
        }


class ObjectStorageManager:
    """Manages object storage with automatic backend selection"""
    
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        self._storage: Optional[ObjectStorage] = None
    
    @property
    def storage(self) -> ObjectStorage:
        if self._storage is None:
            self._storage = self._create_storage()
        return self._storage
    
    def _create_storage(self) -> ObjectStorage:
        if self.settings.storage_type == "s3":
            return S3Storage(self.settings)
        elif self.settings.storage_type == "local":
            return LocalStorage(self.settings)
        else:
            raise ValueError(f"Unknown storage type: {self.settings.storage_type}")
    
    async def put_media(
        self,
        tenant_id: str,
        media_id: str,
        filename: str,
        data: BinaryIO,
        content_type: Optional[str] = None,
    ) -> tuple[str, str]:
        """Upload media file with organized path structure"""
        if content_type is None:
            content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        
        # Generate storage key: tenant/media_type/date/media_id/filename
        date_str = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        ext = Path(filename).suffix
        key = f"tenants/{tenant_id}/media/{date_str}/{media_id}{ext}"
        
        storage_path = await self.storage.put_object(
            key=key,
            data=data,
            content_type=content_type,
            metadata={
                "tenant_id": tenant_id,
                "media_id": media_id,
                "original_filename": filename,
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        
        return storage_path, key
    
    async def get_media_url(
        self,
        key: str,
        expiration: int = 3600,
    ) -> Optional[str]:
        """Get presigned download URL"""
        return await self.storage.get_presigned_url(key, expiration=expiration)
    
    async def delete_media(self, key: str) -> bool:
        """Delete media file"""
        return await self.storage.delete_object(key)


# Global instance
_object_storage_manager: Optional[ObjectStorageManager] = None


def get_object_storage() -> ObjectStorageManager:
    """Get global object storage manager instance"""
    global _object_storage_manager
    if _object_storage_manager is None:
        _object_storage_manager = ObjectStorageManager()
    return _object_storage_manager

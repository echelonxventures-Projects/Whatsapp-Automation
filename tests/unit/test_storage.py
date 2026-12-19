"""
Unit tests for object storage module.
Tests local/S3 storage, presigned URLs, and media handling.
"""

import hashlib
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from whatsapp_sync.config import TestSettings
from whatsapp_sync.storage.object_storage import (
    LocalStorage,
    S3Storage,
    ObjectStorageManager,
    get_object_storage,
)


class TestLocalStorage:
    """Test LocalStorage class"""

    @pytest.fixture
    def local_storage(self, tmp_path: Path, test_settings: TestSettings) -> LocalStorage:
        """Create local storage with temp directory"""
        test_settings.storage_local_path = str(tmp_path / "media")
        return LocalStorage(test_settings)

    @pytest.mark.asyncio
    async def test_put_object(self, local_storage: LocalStorage):
        """Test uploading object"""
        data = b"test file content"
        key = "test/file.txt"
        content_type = "text/plain"

        storage_path = await local_storage.put_object(key, data, content_type)

        assert storage_path == str(local_storage.base_path / key)
        assert (local_storage.base_path / key).exists()
        assert (local_storage.base_path / key).read_bytes() == data

        # Check metadata file
        meta_path = local_storage.base_path / key / ".meta"
        # Actually it's key + .meta
        meta_file = local_storage.base_path / (key + ".meta")
        assert meta_file.exists()

    @pytest.mark.asyncio
    async def test_put_object_creates_directories(self, local_storage: LocalStorage):
        """Test upload creates parent directories"""
        data = b"content"
        key = "deep/nested/path/file.txt"

        storage_path = await local_storage.put_object(key, data, "text/plain")

        assert (local_storage.base_path / key).exists()

    @pytest.mark.asyncio
    async def test_get_object(self, local_storage: LocalStorage):
        """Test downloading object"""
        key = "test/file.txt"
        data = b"test content"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(data)

        result = await local_storage.get_object(key)
        assert result == data

    @pytest.mark.asyncio
    async def test_get_object_not_found(self, local_storage: LocalStorage):
        """Test downloading non-existent object"""
        result = await local_storage.get_object("nonexistent.txt")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_object_stream(self, local_storage: LocalStorage):
        """Test getting object as stream"""
        key = "test/file.txt"
        data = b"stream content"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(data)

        stream = await local_storage.get_object_stream(key)
        assert stream is not None
        content = stream.read()
        assert content == data
        stream.close()

    @pytest.mark.asyncio
    async def test_delete_object(self, local_storage: LocalStorage):
        """Test deleting object"""
        key = "test/file.txt"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(b"data")
        (local_storage.base_path / (key + ".meta")).write_text('{"content_type": "text/plain"}')

        result = await local_storage.delete_object(key)
        assert result is True
        assert not (local_storage.base_path / key).exists()
        assert not (local_storage.base_path / (key + ".meta")).exists()

    @pytest.mark.asyncio
    async def test_delete_object_not_found(self, local_storage: LocalStorage):
        """Test deleting non-existent object"""
        result = await local_storage.delete_object("nonexistent.txt")
        assert result is False

    @pytest.mark.asyncio
    async def test_object_exists(self, local_storage: LocalStorage):
        """Test checking object existence"""
        key = "test/file.txt"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(b"data")

        assert await local_storage.object_exists(key) is True
        assert await local_storage.object_exists("nonexistent.txt") is False

    @pytest.mark.asyncio
    async def test_get_presigned_url_local(self, local_storage: LocalStorage):
        """Test presigned URL for local storage returns file:// URI"""
        key = "test/file.txt"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(b"data")

        url = await local_storage.get_presigned_url(key)
        assert url is not None
        assert url.startswith("file://")

    @pytest.mark.asyncio
    async def test_get_presigned_url_not_found(self, local_storage: LocalStorage):
        """Test presigned URL for non-existent file"""
        url = await local_storage.get_presigned_url("nonexistent.txt")
        assert url is None

    @pytest.mark.asyncio
    async def test_get_object_metadata(self, local_storage: LocalStorage):
        """Test getting object metadata"""
        key = "test/file.txt"
        (local_storage.base_path / key).parent.mkdir(parents=True)
        (local_storage.base_path / key).write_bytes(b"test data")
        (local_storage.base_path / (key + ".meta")).write_text('{"content_type": "text/plain", "custom": "value"}')

        metadata = await local_storage.get_object_metadata(key)

        assert metadata is not None
        assert metadata["content_type"] == "text/plain"
        assert metadata["content_length"] == 9
        assert metadata["metadata"]["custom"] == "value"
        assert "last_modified" in metadata
        assert "etag" in metadata


class TestS3Storage:
    """Test S3Storage class"""

    @pytest.fixture
    def s3_storage(self, test_settings: TestSettings) -> S3Storage:
        """Create S3 storage with mocked client"""
        test_settings.s3_endpoint = "http://localhost:9000"
        test_settings.s3_access_key = "test-access"
        test_settings.s3_secret_key = "test-secret"
        test_settings.s3_bucket = "test-bucket"
        test_settings.s3_region = "us-east-1"
        test_settings.s3_use_ssl = False

        with patch("whatsapp_sync.storage.object_storage.boto3.client") as mock_boto:
            mock_client = MagicMock()
            mock_boto.return_value = mock_client
            storage = S3Storage(test_settings)
            storage._client = mock_client
            return storage

    @pytest.mark.asyncio
    async def test_put_object(self, s3_storage: S3Storage):
        """Test uploading to S3"""
        data = b"test content"
        key = "test/file.txt"
        content_type = "text/plain"

        s3_storage.client.head_bucket.return_value = {}
        s3_storage.client.upload_fileobj = MagicMock()

        storage_path = await s3_storage.put_object(key, data, content_type)

        assert storage_path == f"s3://{s3_storage.settings.s3_bucket}/{key}"
        s3_storage.client.upload_fileobj.assert_called_once()

        # Check ExtraArgs
        call_kwargs = s3_storage.client.upload_fileobj.call_args.kwargs
        assert call_kwargs["ExtraArgs"]["ContentType"] == content_type

    @pytest.mark.asyncio
    async def test_put_object_creates_bucket(self, s3_storage: S3Storage):
        """Test bucket creation if not exists"""
        data = b"test"
        key = "test.txt"

        # Simulate bucket not found
        error = ClientError(
            {"Error": {"Code": "404", "Message": "Not Found"}},
            "HeadBucket"
        )
        s3_storage.client.head_bucket.side_effect = error
        s3_storage.client.create_bucket = MagicMock()
        s3_storage.client.upload_fileobj = MagicMock()

        await s3_storage.put_object(key, data, "text/plain")

        s3_storage.client.create_bucket.assert_called_once_with(Bucket=s3_storage.settings.s3_bucket)

    @pytest.mark.asyncio
    async def test_get_object(self, s3_storage: S3Storage):
        """Test downloading from S3"""
        key = "test/file.txt"
        expected_data = b"s3 content"

        mock_response = {"Body": MagicMock()}
        mock_response["Body"].read.return_value = expected_data
        s3_storage.client.get_object.return_value = mock_response

        result = await s3_storage.get_object(key)
        assert result == expected_data

    @pytest.mark.asyncio
    async def test_get_object_not_found(self, s3_storage: S3Storage):
        """Test downloading non-existent from S3"""
        key = "nonexistent.txt"

        error = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "Not Found"}},
            "GetObject"
        )
        s3_storage.client.get_object.side_effect = error

        result = await s3_storage.get_object(key)
        assert result is None

    @pytest.mark.asyncio
    async def test_delete_object(self, s3_storage: S3Storage):
        """Test deleting from S3"""
        key = "test/file.txt"
        s3_storage.client.delete_object = MagicMock()

        result = await s3_storage.delete_object(key)
        assert result is True
        s3_storage.client.delete_object.assert_called_once_with(Bucket=s3_storage.settings.s3_bucket, Key=key)

    @pytest.mark.asyncio
    async def test_object_exists(self, s3_storage: S3Storage):
        """Test checking object existence in S3"""
        key = "test/file.txt"
        s3_storage.client.head_object.return_value = {}

        assert await s3_storage.object_exists(key) is True

    @pytest.mark.asyncio
    async def test_object_exists_not_found(self, s3_storage: S3Storage):
        """Test object not found in S3"""
        key = "nonexistent.txt"

        error = ClientError(
            {"Error": {"Code": "404", "Message": "Not Found"}},
            "HeadObject"
        )
        s3_storage.client.head_object.side_effect = error

        assert await s3_storage.object_exists(key) is False

    @pytest.mark.asyncio
    async def test_get_presigned_url_get(self, s3_storage: S3Storage):
        """Test generating presigned GET URL"""
        key = "test/file.txt"
        expected_url = "https://s3.amazonaws.com/bucket/key?signed"
        s3_storage.client.generate_presigned_url.return_value = expected_url

        url = await s3_storage.get_presigned_url(key, expiration=3600, method="GET")

        assert url == expected_url
        s3_storage.client.generate_presigned_url.assert_called_once_with(
            "get_object",
            Params={"Bucket": s3_storage.settings.s3_bucket, "Key": key},
            ExpiresIn=3600,
        )

    @pytest.mark.asyncio
    async def test_get_presigned_url_put(self, s3_storage: S3Storage):
        """Test generating presigned PUT URL"""
        key = "test/file.txt"
        expected_url = "https://s3.amazonaws.com/bucket/key?signed"
        s3_storage.client.generate_presigned_url.return_value = expected_url

        url = await s3_storage.get_presigned_url(key, expiration=3600, method="PUT")

        assert url == expected_url
        s3_storage.client.generate_presigned_url.assert_called_once_with(
            "put_object",
            Params={"Bucket": s3_storage.settings.s3_bucket, "Key": key},
            ExpiresIn=3600,
        )

    @pytest.mark.asyncio
    async def test_get_presigned_url_invalid_method(self, s3_storage: S3Storage):
        """Test presigned URL with invalid method"""
        with pytest.raises(ValueError, match="Unsupported method"):
            await s3_storage.get_presigned_url("key", method="DELETE")

    @pytest.mark.asyncio
    async def test_get_object_metadata(self, s3_storage: S3Storage):
        """Test getting S3 object metadata"""
        key = "test/file.txt"
        mock_response = {
            "ContentType": "image/jpeg",
            "ContentLength": 1024,
            "LastModified": datetime.now(timezone.utc),
            "ETag": '"abc123"',
            "Metadata": {"custom": "value"},
        }
        s3_storage.client.head_object.return_value = mock_response

        metadata = await s3_storage.get_object_metadata(key)

        assert metadata is not None
        assert metadata["content_type"] == "image/jpeg"
        assert metadata["content_length"] == 1024
        assert metadata["etag"] == "abc123"
        assert metadata["metadata"]["custom"] == "value"


class TestObjectStorageManager:
    """Test ObjectStorageManager class"""

    @pytest.fixture
    def manager(self, test_settings: TestSettings) -> ObjectStorageManager:
        """Create storage manager"""
        return ObjectStorageManager(test_settings)

    def test_create_storage_s3(self, test_settings: TestSettings):
        """Test S3 storage creation"""
        test_settings.storage_type = "s3"
        manager = ObjectStorageManager(test_settings)

        with patch("whatsapp_sync.storage.object_storage.S3Storage") as mock_s3:
            storage = manager._create_storage()
            assert isinstance(storage, mock_s3.return_value.__class__)

    def test_create_storage_local(self, test_settings: TestSettings):
        """Test local storage creation"""
        test_settings.storage_type = "local"
        manager = ObjectStorageManager(test_settings)

        with patch("whatsapp_sync.storage.object_storage.LocalStorage") as mock_local:
            storage = manager._create_storage()
            assert isinstance(storage, mock_local.return_value.__class__)

    def test_create_storage_invalid(self, test_settings: TestSettings):
        """Test invalid storage type"""
        test_settings.storage_type = "invalid"
        manager = ObjectStorageManager(test_settings)

        with pytest.raises(ValueError, match="Unknown storage type"):
            manager._create_storage()

    @pytest.mark.asyncio
    async def test_put_media(self, manager: ObjectStorageManager):
        """Test uploading media with organized path"""
        tenant_id = "tenant123"
        media_id = "media456"
        filename = "photo.jpg"
        data = b"image data"
        content_type = "image/jpeg"

        mock_storage = AsyncMock()
        mock_storage.put_object = AsyncMock(return_value="storage/path")
        manager.storage = mock_storage

        storage_path, key = await manager.put_media(
            tenant_id=tenant_id,
            media_id=media_id,
            filename=filename,
            data=data,
            content_type=content_type,
        )

        assert storage_path == "storage/path"
        assert key.startswith(f"tenants/{tenant_id}/media/")
        assert media_id in key
        assert key.endswith(".jpg")

        mock_storage.put_object.assert_called_once()
        call_kwargs = mock_storage.put_object.call_args.kwargs
        assert call_kwargs["key"] == key
        assert call_kwargs["content_type"] == content_type
        assert call_kwargs["metadata"]["tenant_id"] == tenant_id
        assert call_kwargs["metadata"]["media_id"] == media_id

    @pytest.mark.asyncio
    async def test_get_media_url(self, manager: ObjectStorageManager):
        """Test getting media download URL"""
        key = "tenants/tenant123/media/2024/01/01/media456.jpg"
        expected_url = "https://signed-url"

        mock_storage = AsyncMock()
        mock_storage.get_presigned_url = AsyncMock(return_value=expected_url)
        manager.storage = mock_storage

        url = await manager.get_media_url(key, expiration=3600)

        assert url == expected_url
        mock_storage.get_presigned_url.assert_called_once_with(key, expiration=3600)

    @pytest.mark.asyncio
    async def test_delete_media(self, manager: ObjectStorageManager):
        """Test deleting media"""
        key = "tenants/tenant123/media/key.jpg"

        mock_storage = AsyncMock()
        mock_storage.delete_object = AsyncMock(return_value=True)
        manager.storage = mock_storage

        result = await manager.delete_media(key)

        assert result is True
        mock_storage.delete_object.assert_called_once_with(key)


class TestObjectStorageManagerSingleton:
    """Test ObjectStorageManager singleton"""

    def test_get_object_storage_returns_same_instance(self, test_settings: TestSettings):
        """Test get_object_storage returns cached instance"""
        import whatsapp_sync.storage.object_storage
        whatsapp_sync.storage.object_storage._object_storage_manager = None

        with patch("whatsapp_sync.storage.object_storage.get_settings", return_value=test_settings):
            with patch("whatsapp_sync.storage.object_storage.ObjectStorageManager._create_storage"):
                m1 = get_object_storage()
                m2 = get_object_storage()
                assert m1 is m2


class TestMediaUploadPath:
    """Test media upload path generation"""

    @pytest.mark.asyncio
    async def test_put_media_path_structure(self, test_settings: TestSettings):
        """Test media path has correct structure"""
        test_settings.storage_type = "local"

        with patch("whatsapp_sync.storage.object_storage.LocalStorage") as mock_local:
            mock_storage = AsyncMock()
            mock_storage.put_object = AsyncMock(return_value="path")
            mock_local.return_value = mock_storage

            manager = ObjectStorageManager(test_settings)
            manager.storage = mock_storage

            await manager.put_media(
                tenant_id="tenant1",
                media_id="media1",
                filename="test.png",
                data=b"data",
                content_type="image/png",
            )

            call_args = mock_storage.put_object.call_args
            key = call_args.kwargs["key"]

            # Path should be: tenants/{tenant_id}/media/{YYYY}/{MM}/{DD}/{media_id}{ext}
            assert key.startswith("tenants/tenant1/media/")
            assert "media1" in key
            assert key.endswith(".png")
            # Check date components
            now = datetime.now(timezone.utc)
            assert str(now.year) in key
            assert f"{now.month:02d}" in key
            assert f"{now.day:02d}" in key


class TestStorageErrorHandling:
    """Test error handling in storage operations"""

    @pytest.mark.asyncio
    async def test_s3_put_object_error(self, s3_storage: S3Storage):
        """Test S3 put_object error handling"""
        error = ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "Access Denied"}},
            "PutObject"
        )
        s3_storage.client.upload_fileobj.side_effect = error

        with pytest.raises(ClientError):
            await s3_storage.put_object("key", b"data", "text/plain")

    @pytest.mark.asyncio
    async def test_local_put_object_permission_error(self, local_storage: LocalStorage, tmp_path: Path):
        """Test local storage permission error"""
        # Make directory read-only
        readonly_dir = tmp_path / "readonly"
        readonly_dir.mkdir()
        readonly_dir.chmod(0o555)

        local_storage.base_path = readonly_dir

        try:
            with pytest.raises(PermissionError):
                await local_storage.put_object("file.txt", b"data", "text/plain")
        finally:
            readonly_dir.chmod(0o755)


class TestConcurrentOperations:
    """Test concurrent storage operations"""

    @pytest.mark.asyncio
    async def test_concurrent_uploads(self, local_storage: LocalStorage):
        """Test concurrent file uploads"""
        import asyncio

        async def upload_file(index):
            key = f"concurrent/file_{index}.txt"
            data = f"content {index}".encode()
            return await local_storage.put_object(key, data, "text/plain")

        tasks = [upload_file(i) for i in range(20)]
        results = await asyncio.gather(*tasks)

        assert len(results) == 20
        for i, path in enumerate(results):
            assert f"file_{i}.txt" in path

    @pytest.mark.asyncio
    async def test_concurrent_reads(self, local_storage: LocalStorage):
        """Test concurrent file reads"""
        import asyncio

        # Pre-populate files
        for i in range(10):
            key = f"read_test/file_{i}.txt"
            (local_storage.base_path / key).parent.mkdir(parents=True)
            (local_storage.base_path / key).write_bytes(f"data {i}".encode())

        async def read_file(index):
            key = f"read_test/file_{index}.txt"
            return await local_storage.get_object(key)

        tasks = [read_file(i) for i in range(10)]
        results = await asyncio.gather(*tasks)

        assert len(results) == 10
        for i, data in enumerate(results):
            assert data == f"data {i}".encode()
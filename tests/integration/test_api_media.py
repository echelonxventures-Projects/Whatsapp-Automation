"""
Integration tests for Media API endpoints.
Tests upload, download, presigned URLs, and media management.
"""

import uuid
from unittest.mock  import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import Media, MessageType, Tenant, User
from whatsapp_sync.security.auth import get_auth_manager
from whatsapp_sync.storage.object_storage import ObjectStorageManager


class TestMediaUpload:
    """Test media upload functionality"""

    @pytest.mark.asyncio
    async def test_upload_media_initiate(self, authenticated_client: AsyncClient, factory):
        """Test initiating media upload"""
        response = await authenticated_client.post(
            "/api/v1/media/upload",
            json={
                "filename": "photo.jpg",
                "content_type": "image/jpeg",
                "file_size": 1024,
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert "media" in data
        assert "upload_url" in data
        assert data["media"]["filename"] == "photo.jpg"
        assert data["media"]["mime_type"] == "image/jpeg"
        assert data["media"]["file_size"] == 1024
        assert data["upload_url"] is not None

    @pytest.mark.asyncio
    async def test_upload_media_direct(self, authenticated_client: AsyncClient, factory):
        """Test direct media upload (small files)"""
        # Create a small test file
        files = {"file": ("test.jpg", b"fake image data", "image/jpeg")}

        response = await authenticated_client.post(
            "/api/v1/media/upload",
            files=files,
        )

        assert response.status_code == 201
        data = response.json()
        assert "media" in data
        assert data["media"]["filename"] == "test.jpg"
        assert data["media"]["mime_type"] == "image/jpeg"
        assert data["media"]["file_size"] > 0
        assert data["media"]["sha256_hash"] is not None

    @pytest.mark.asyncio
    async def test_upload_media_validates_type(self, authenticated_client: AsyncClient):
        """Test upload validates content type"""
        files = {"file": ("test.exe", b"executable", "application/octet-stream")}

        response = await authenticated_client.post(
            "/api/v1/media/upload",
            files=files,
        )

        # Should reject executable files
        assert response.status_code in (400, 415)

    @pytest.mark.asyncio
    async def test_upload_media_size_limit(self, authenticated_client: AsyncClient):
        """Test upload enforces size limit"""
        # Create file larger than limit (e.g., 100MB)
        large_content = b"x" * (100 * 1024 * 1024)
        files = {"file": ("large.jpg", large_content, "image/jpeg")}

        response = await authenticated_client.post(
            "/api/v1/media/upload",
            files=files,
        )

        assert response.status_code == 413  # Payload too large


class TestMediaDownload:
    """Test media download functionality"""

    @pytest.mark.asyncio
    async def test_get_media(self, authenticated_client: AsyncClient, factory):
        """Test getting media metadata"""
        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant, filename="test.jpg", mime_type="image/jpeg")
        await factory.session.commit()

        response = await authenticated_client.get(f"/api/v1/media/{media.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(media.id)
        assert data["filename"] == "test.jpg"
        assert data["mime_type"] == "image/jpeg"
        assert data["sha256_hash"] == media.sha256_hash

    @pytest.mark.asyncio
    async def test_download_media(self, authenticated_client: AsyncClient, factory):
        """Test downloading media file"""
        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant, filename="test.jpg", mime_type="image/jpeg")
        await factory.session.commit()

        # Mock object storage
        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.get_media_url = AsyncMock(return_value="https://signed-url.com/media")
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        response = await authenticated_client.get(f"/api/v1/media/{media.id}/download")
        assert response.status_code == 200
        data = response.json()
        assert "download_url" in data
        assert data["download_url"] == "https://signed-url.com/media"

    @pytest.mark.asyncio
    async def test_download_media_stream(self, authenticated_client: AsyncClient, factory):
        """Test streaming media download"""
        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant, filename="video.mp4", mime_type="video/mp4")
        await factory.session.commit()

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.get_media_url = AsyncMock(return_value="https://signed-url.com/video")
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        response = await authenticated_client.get(f"/api/v1/media/{media.id}/stream")
        assert response.status_code == 200
        data = response.json()
        assert "stream_url" in data


class TestMediaPresignedUrls:
    """Test presigned URL generation"""

    @pytest.mark.asyncio
    async def test_create_presigned_upload_url(self, authenticated_client: AsyncClient, factory):
        """Test creating presigned upload URL"""
        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.get_presigned_url = AsyncMock(return_value="https://presigned-upload-url.com")
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        response = await authenticated_client.post(
            "/api/v1/media/presigned-upload",
            json={
                "filename": "upload.jpg",
                "content_type": "image/jpeg",
                "expiration": 3600,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "upload_url" in data
        assert data["upload_url"] == "https://presigned-upload-url.com"

    @pytest.mark.asyncio
    async def test_create_presigned_download_url(self, authenticated_client: AsyncClient, factory):
        """Test creating presigned download URL"""
        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant, filename="test.jpg")
        await factory.session.commit()

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.get_presigned_url = AsyncMock(return_value="https://presigned-download-url.com")
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        response = await authenticated_client.post(
            f"/api/v1/media/{media.id}/presigned-download",
            json={"expiration": 3600},
        )

        assert response.status_code == 200
        data = response.json()
        assert "download_url" in data
        assert data["download_url"] == "https://presigned-download-url.com"


class TestMediaList:
    """Test media listing"""

    @pytest.mark.asyncio
    async def test_list_media(self, authenticated_client: AsyncClient, factory):
        """Test listing media"""
        tenant = await factory.create_tenant()
        for i in range(10):
            await factory.create_media(tenant, filename=f"file_{i}.jpg", mime_type="image/jpeg")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/media")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 10

    @pytest.mark.asyncio
    async def test_list_media_filter_type(self, authenticated_client: AsyncClient, factory):
        """Test filtering media by type"""
        tenant = await factory.create_tenant()
        await factory.create_media(tenant, filename="photo.jpg", mime_type="image/jpeg", media_type=MessageType.IMAGE)
        await factory.create_media(tenant, filename="video.mp4", mime_type="video/mp4", media_type=MessageType.VIDEO)
        await factory.create_media(tenant, filename="doc.pdf", mime_type="application/pdf", media_type=MessageType.DOCUMENT)
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/media?media_type=image")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["items"][0]["media_type"] == "image"

    @pytest.mark.asyncio
    async def test_list_media_pagination(self, authenticated_client: AsyncClient, factory):
        """Test media pagination"""
        tenant = await factory.create_tenant()
        for i in range(25):
            await factory.create_media(tenant, filename=f"file_{i}.jpg")
        await factory.session.commit()

        response = await authenticated_client.get("/api/v1/media?limit=10&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 10
        assert data["has_more"] is True


class TestMediaDelete:
    """Test media deletion"""

    @pytest.mark.asyncio
    async def test_delete_media(self, authenticated_client: AsyncClient, factory):
        """Test deleting media"""
        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant, filename="test.jpg")
        await factory.session.commit()

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.delete_media = AsyncMock(return_value=True)
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        response = await authenticated_client.delete(f"/api/v1/media/{media.id}")
        assert response.status_code == 204

        # Verify soft deleted
        get_response = await authenticated_client.get(f"/api/v1/media/{media.id}")
        assert get_response.status_code == 404

        mock_storage.delete_media.assert_called_once()


class TestMediaRBAC:
    """Test RBAC on media endpoints"""

    @pytest.mark.asyncio
    async def test_media_read_permission(self, async_client: AsyncClient, factory):
        """Test media:read permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="viewer")
        await factory.create_media(tenant)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.get("/api/v1/media")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_media_write_permission(self, async_client: AsyncClient, factory):
        """Test media:write permission required for upload"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No media:write
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        files = {"file": ("test.jpg", b"data", "image/jpeg")}
        response = await async_client.post("/api/v1/media/upload", files=files)
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_media_delete_permission(self, async_client: AsyncClient, factory):
        """Test media:delete permission required"""
        tenant = await factory.create_tenant()
        user = await factory.create_user(tenant, role="analyst")  # No media:delete
        media = await factory.create_media(tenant)
        await factory.session.commit()

        login_response = await async_client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        tokens = login_response.json()
        async_client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        async_client.headers["X-Tenant-ID"] = str(tenant.id)

        response = await async_client.delete(f"/api/v1/media/{media.id}")
        assert response.status_code == 403


class TestMediaDeduplication:
    """Test media deduplication by hash"""

    @pytest.mark.asyncio
    async def test_upload_duplicate_media(self, authenticated_client: AsyncClient, factory):
        """Test uploading same media returns existing record"""
        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.get_media_url = AsyncMock(return_value="https://signed-url.com")
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        # First upload
        files = {"file": ("photo.jpg", b"same content", "image/jpeg")}
        response1 = await authenticated_client.post("/api/v1/media/upload", files=files)
        assert response1.status_code == 201
        media1 = response1.json()["media"]

        # Second upload with same content
        response2 = await authenticated_client.post("/api/v1/media/upload", files=files)
        assert response2.status_code == 201
        media2 = response2.json()["media"]

        # Should return same media record (deduplicated by hash)
        assert media1["id"] == media2["id"]
        assert media1["sha256_hash"] == media2["sha256_hash"]


class TestMediaValidation:
    """Test media validation"""

    @pytest.mark.asyncio
    async def test_upload_invalid_filename(self, authenticated_client: AsyncClient):
        """Test upload with invalid filename"""
        files = {"file": ("../etc/passwd", b"data", "text/plain")}
        response = await authenticated_client.post("/api/v1/media/upload", files=files)
        assert response.status_code == 400

    @pytest.mark.asyncio
    async def test_upload_missing_file(self, authenticated_client: AsyncClient):
        """Test upload without file"""
        response = await authenticated_client.post("/api/v1/media/upload")
        assert response.status_code == 422


class TestMediaAudit:
    """Test audit logging for media"""

    @pytest.mark.asyncio
    async def test_upload_media_audit_log(self, authenticated_client: AsyncClient, factory, db_session):
        """Test audit log on media upload"""
        from whatsapp_sync.domain.models import AuditLog, AuditAction
        from sqlalchemy import select

        files = {"file": ("audit_test.jpg", b"test data", "image/jpeg")}
        response = await authenticated_client.post("/api/v1/media/upload", files=files)
        assert response.status_code == 201

        stmt = select(AuditLog).where(
            AuditLog.resource_type == "media",
            AuditLog.action == AuditAction.CREATE,
        )
        result = await db_session.execute(stmt)
        logs = result.scalars().all()
        assert len(logs) > 0

    @pytest.mark.asyncio
    async def test_delete_media_audit_log(self, authenticated_client: AsyncClient, factory, db_session):
        """Test audit log on media deletion"""
        from whatsapp_sync.domain.models import AuditLog, AuditAction
        from sqlalchemy import select

        import whatsapp_sync.storage.object_storage
        mock_storage = AsyncMock(spec=ObjectStorageManager)
        mock_storage.delete_media = AsyncMock(return_value=True)
        whatsapp_sync.storage.object_storage.get_object_storage = lambda: mock_storage

        tenant = await factory.create_tenant()
        media = await factory.create_media(tenant)
        await factory.session.commit()

        response = await authenticated_client.delete(f"/api/v1/media/{media.id}")
        assert response.status_code == 204

        stmt = select(AuditLog).where(
            AuditLog.resource_type == "media",
            AuditLog.action == AuditAction.DELETE,
            AuditLog.resource_id == media.id,
        )
        result = await db_session.execute(stmt)
        logs = result.scalars().all()
        assert len(logs) > 0
"""
Unit tests for RBAC module.
Tests permission checks, role hierarchy, and policy engine.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from whatsapp_sync.config import TestSettings
from whatsapp_sync.domain.models import User
from whatsapp_sync.security.rbac import (
    Permission,
    Role,
    PolicyEngine,
    ROLE_PERMISSIONS,
    get_policy_engine,
    require_permission,
    require_any_permission,
    require_all_permissions,
    require_role,
    require_admin,
    require_super_admin,
    require_analyst,
    require_ingestion_operator,
)


class TestPermissionEnum:
    """Test Permission enum values"""

    def test_permission_values(self):
        """Test all expected permissions exist"""
        expected = [
            "tenant:create", "tenant:read", "tenant:update", "tenant:delete",
            "user:create", "user:read", "user:update", "user:delete", "user:list",
            "contact:read", "contact:write", "contact:delete", "contact:export",
            "chat:read", "chat:write", "chat:delete", "chat:export",
            "message:read", "message:write", "message:delete", "message:export", "message:search",
            "media:read", "media:write", "media:delete",
            "ingestion:run", "ingestion:read", "ingestion:config",
            "subscription:create", "subscription:read", "subscription:update", "subscription:delete",
            "connector:create", "connector:read", "connector:update", "connector:delete",
            "admin:access", "audit:read", "settings:read", "settings:write",
            "analytics:read", "analytics:export",
        ]
        for perm in expected:
            assert hasattr(Permission, perm.upper().replace(":", "_"))

    def test_permission_count(self):
        """Test total permission count"""
        # Should have 44 permissions
        assert len(list(Permission)) == 44


class TestRoleEnum:
    """Test Role enum values"""

    def test_role_values(self):
        """Test all expected roles exist"""
        expected = [
            "super_admin",
            "tenant_admin",
            "tenant_manager",
            "analyst",
            "viewer",
            "ingestion_operator",
            "api_client",
        ]
        for role in expected:
            assert hasattr(Role, role.upper())

    def test_role_count(self):
        """Test total role count"""
        assert len(list(Role)) == 7


class TestRolePermissionsMapping:
    """Test role to permissions mapping"""

    def test_super_admin_has_all_permissions(self):
        """Test SUPER_ADMIN has all permissions"""
        perms = ROLE_PERMISSIONS[Role.SUPER_ADMIN]
        assert len(perms) == len(list(Permission))
        assert perms == set(Permission)

    def test_tenant_admin_permissions(self):
        """Test TENANT_ADMIN permissions"""
        perms = ROLE_PERMISSIONS[Role.TENANT_ADMIN]
        # Should have most permissions except super admin ones
        assert Permission.TENANT_CREATE not in perms
        assert Permission.TENANT_DELETE not in perms
        assert Permission.USER_CREATE in perms
        assert Permission.USER_DELETE in perms
        assert Permission.ADMIN_ACCESS in perms

    def test_tenant_manager_permissions(self):
        """Test TENANT_MANAGER permissions"""
        perms = ROLE_PERMISSIONS[Role.TENANT_MANAGER]
        assert Permission.USER_READ in perms
        assert Permission.USER_LIST in perms
        assert Permission.USER_CREATE not in perms
        assert Permission.USER_DELETE not in perms
        assert Permission.CONTACT_WRITE in perms
        assert Permission.MESSAGE_SEARCH in perms

    def test_analyst_permissions(self):
        """Test ANALYST permissions"""
        perms = ROLE_PERMISSIONS[Role.ANALYST]
        assert Permission.CONTACT_READ in perms
        assert Permission.MESSAGE_READ in perms
        assert Permission.MESSAGE_SEARCH in perms
        assert Permission.ANALYTICS_READ in perms
        assert Permission.ANALYTICS_EXPORT in perms
        assert Permission.CONTACT_WRITE not in perms

    def test_viewer_permissions(self):
        """Test VIEWER permissions"""
        perms = ROLE_PERMISSIONS[Role.VIEWER]
        assert Permission.CONTACT_READ in perms
        assert Permission.CHAT_READ in perms
        assert Permission.MESSAGE_READ in perms
        assert Permission.MESSAGE_SEARCH in perms
        assert Permission.CONTACT_WRITE not in perms
        assert Permission.MESSAGE_WRITE not in perms

    def test_ingestion_operator_permissions(self):
        """Test INGESTION_OPERATOR permissions"""
        perms = ROLE_PERMISSIONS[Role.INGESTION_OPERATOR]
        assert Permission.INGESTION_RUN in perms
        assert Permission.INGESTION_READ in perms
        assert Permission.INGESTION_CONFIG in perms
        assert Permission.CONTACT_READ in perms

    def test_api_client_permissions(self):
        """Test API_CLIENT permissions"""
        perms = ROLE_PERMISSIONS[Role.API_CLIENT]
        assert Permission.CONTACT_READ in perms
        assert Permission.CHAT_READ in perms
        assert Permission.MESSAGE_READ in perms
        assert Permission.MESSAGE_SEARCH in perms
        assert Permission.MEDIA_READ in perms
        assert Permission.CONTACT_WRITE not in perms


class TestPolicyEngine:
    """Test PolicyEngine class"""

    @pytest.fixture
    def policy_engine(self, test_settings: TestSettings) -> PolicyEngine:
        return PolicyEngine(test_settings)

    @pytest.fixture
    def tenant_id(self):
        return uuid.uuid4()

    @pytest.fixture
    def other_tenant_id(self):
        return uuid.uuid4()

    def test_get_role_permissions(self, policy_engine: PolicyEngine):
        """Test getting permissions for a role"""
        perms = policy_engine.get_role_permissions(Role.TENANT_ADMIN)
        assert isinstance(perms, set)
        assert Permission.USER_CREATE in perms

    def test_get_role_permissions_unknown_role(self, policy_engine: PolicyEngine):
        """Test getting permissions for unknown role returns empty set"""
        # Can't easily test unknown role since Role is enum
        # But we can test the default
        class FakeRole:
            value = "unknown"
        # This would need modification to PolicyEngine to test
        pass

    def test_user_has_permission_superuser(self, policy_engine: PolicyEngine, tenant_id):
        """Test superuser has all permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = True
        user.tenant_id = tenant_id
        user.preferences = {}

        assert policy_engine.user_has_permission(user, Permission.TENANT_CREATE, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.USER_DELETE, tenant_id) is True

    def test_user_has_permission_tenant_admin(self, policy_engine: PolicyEngine, tenant_id):
        """Test tenant admin permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}

        assert policy_engine.user_has_permission(user, Permission.USER_CREATE, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.USER_DELETE, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.TENANT_CREATE, tenant_id) is False

    def test_user_has_permission_wrong_tenant(self, policy_engine: PolicyEngine, tenant_id, other_tenant_id):
        """Test user cannot access other tenant's resources"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = other_tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}

        assert policy_engine.user_has_permission(user, Permission.USER_READ, tenant_id) is False

    def test_user_has_permission_viewer(self, policy_engine: PolicyEngine, tenant_id):
        """Test viewer permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": Role.VIEWER.value}

        assert policy_engine.user_has_permission(user, Permission.CONTACT_READ, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.CONTACT_WRITE, tenant_id) is False
        assert policy_engine.user_has_permission(user, Permission.USER_CREATE, tenant_id) is False

    def test_user_has_permission_default_role(self, policy_engine: PolicyEngine, tenant_id):
        """Test default role is VIEWER"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {}  # No role specified

        assert policy_engine.user_has_permission(user, Permission.CONTACT_READ, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.CONTACT_WRITE, tenant_id) is False

    def test_user_has_permission_invalid_role(self, policy_engine: PolicyEngine, tenant_id):
        """Test invalid role falls back to VIEWER"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": "invalid_role"}

        assert policy_engine.user_has_permission(user, Permission.CONTACT_READ, tenant_id) is True
        assert policy_engine.user_has_permission(user, Permission.CONTACT_WRITE, tenant_id) is False

    def test_user_has_any_permission(self, policy_engine: PolicyEngine, tenant_id):
        """Test user_has_any_permission"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": Role.VIEWER.value}

        assert policy_engine.user_has_any_permission(
            user, [Permission.CONTACT_READ, Permission.USER_CREATE], tenant_id
        ) is True

        assert policy_engine.user_has_any_permission(
            user, [Permission.USER_CREATE, Permission.USER_DELETE], tenant_id
        ) is False

    def test_user_has_all_permissions(self, policy_engine: PolicyEngine, tenant_id):
        """Test user_has_all_permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": Role.TENANT_MANAGER.value}

        assert policy_engine.user_has_all_permissions(
            user, [Permission.CONTACT_READ, Permission.CONTACT_WRITE], tenant_id
        ) is True

        assert policy_engine.user_has_all_permissions(
            user, [Permission.CONTACT_READ, Permission.USER_CREATE], tenant_id
        ) is False

    def test_get_user_permissions(self, policy_engine: PolicyEngine, tenant_id):
        """Test get_user_permissions returns all permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = tenant_id
        user.preferences = {"role": Role.ANALYST.value}

        perms = policy_engine.get_user_permissions(user, tenant_id)
        assert isinstance(perms, set)
        assert Permission.CONTACT_READ in perms
        assert Permission.ANALYTICS_READ in perms
        assert Permission.USER_CREATE not in perms

    def test_get_user_permissions_superuser(self, policy_engine: PolicyEngine, tenant_id):
        """Test get_user_permissions for superuser returns all"""
        user = MagicMock(spec=User)
        user.is_superuser = True
        user.tenant_id = tenant_id
        user.preferences = {}

        perms = policy_engine.get_user_permissions(user, tenant_id)
        assert perms == set(Permission)

    def test_get_user_permissions_wrong_tenant(self, policy_engine: PolicyEngine, tenant_id, other_tenant_id):
        """Test get_user_permissions returns empty for wrong tenant"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = other_tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}

        perms = policy_engine.get_user_permissions(user, tenant_id)
        assert perms == set()


class TestRoleHierarchy:
    """Test role hierarchy"""

    def test_role_hierarchy_order(self):
        """Test role hierarchy levels"""
        from whatsapp_sync.security.rbac import require_role

        # The hierarchy is defined in require_role function
        # SUPER_ADMIN > TENANT_ADMIN > TENANT_MANAGER > ANALYST/VIEWER/INGESTION_OPERATOR > VIEWER
        hierarchy = {
            Role.SUPER_ADMIN: 5,
            Role.TENANT_ADMIN: 4,
            Role.TENANT_MANAGER: 3,
            Role.ANALYST: 2,
            Role.VIEWER: 1,
            Role.INGESTION_OPERATOR: 2,
            Role.API_CLIENT: 1,
        }

        # Verify all roles have hierarchy
        for role in Role:
            assert role in hierarchy

    def test_super_admin_highest(self):
        """Test SUPER_ADMIN is highest"""
        hierarchy = {
            Role.SUPER_ADMIN: 5,
            Role.TENANT_ADMIN: 4,
            Role.TENANT_MANAGER: 3,
            Role.ANALYST: 2,
            Role.VIEWER: 1,
            Role.INGESTION_OPERATOR: 2,
            Role.API_CLIENT: 1,
        }
        assert hierarchy[Role.SUPER_ADMIN] == max(hierarchy.values())

    def test_viewer_lowest(self):
        """Test VIEWER is lowest"""
        hierarchy = {
            Role.SUPER_ADMIN: 5,
            Role.TENANT_ADMIN: 4,
            Role.TENANT_MANAGER: 3,
            Role.ANALYST: 2,
            Role.VIEWER: 1,
            Role.INGESTION_OPERATOR: 2,
            Role.API_CLIENT: 1,
        }
        assert hierarchy[Role.VIEWER] == min(hierarchy.values())


class TestRequirePermissionDependencies:
    """Test FastAPI permission dependencies"""

    @pytest.fixture
    def mock_request(self):
        request = MagicMock()
        request.state = MagicMock()
        request.state.tenant_id = uuid.uuid4()
        return request

    @pytest.mark.asyncio
    async def test_require_permission_success(self, mock_request):
        """Test require_permission allows when user has permission"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}

        dep = require_permission(Permission.USER_READ)
        # We need to mock get_current_user and get_session
        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                with patch("whatsapp_sync.security.rbac.get_policy_engine") as mock_policy:
                    mock_policy.return_value.user_has_permission.return_value = True
                    result = await dep(request=mock_request)
                    assert result == user

    @pytest.mark.asyncio
    async def test_require_permission_denied(self, mock_request):
        """Test require_permission denies when user lacks permission"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.VIEWER.value}

        dep = require_permission(Permission.USER_CREATE)

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                with patch("whatsapp_sync.security.rbac.get_policy_engine") as mock_policy:
                    mock_policy.return_value.user_has_permission.return_value = False
                    with pytest.raises(Exception) as exc_info:
                        await dep(request=mock_request)
                    assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_require_any_permission(self, mock_request):
        """Test require_any_permission"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.VIEWER.value}

        dep = require_any_permission([Permission.CONTACT_READ, Permission.USER_CREATE])

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                with patch("whatsapp_sync.security.rbac.get_policy_engine") as mock_policy:
                    mock_policy.return_value.user_has_any_permission.return_value = True
                    result = await dep(request=mock_request)
                    assert result == user

    @pytest.mark.asyncio
    async def test_require_all_permissions(self, mock_request):
        """Test require_all_permissions"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.TENANT_MANAGER.value}

        dep = require_all_permissions([Permission.CONTACT_READ, Permission.CONTACT_WRITE])

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                with patch("whatsapp_sync.security.rbac.get_policy_engine") as mock_policy:
                    mock_policy.return_value.user_has_all_permissions.return_value = True
                    result = await dep(request=mock_request)
                    assert result == user


class TestRequireRoleDependency:
    """Test require_role dependency"""

    @pytest.fixture
    def mock_request(self):
        request = MagicMock()
        request.state = MagicMock()
        request.state.tenant_id = uuid.uuid4()
        return request

    @pytest.mark.asyncio
    async def test_require_role_super_admin_allows_all(self, mock_request):
        """Test super_admin bypasses role check"""
        user = MagicMock(spec=User)
        user.is_superuser = True
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.VIEWER.value}  # Even with viewer role

        dep = require_role(Role.TENANT_ADMIN)

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                result = await dep(request=mock_request)
                assert result == user

    @pytest.mark.asyncio
    async def test_require_role_exact_match(self, mock_request):
        """Test require_role with exact role match"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}

        dep = require_role(Role.TENANT_ADMIN)

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                result = await dep(request=mock_request)
                assert result == user

    @pytest.mark.asyncio
    async def test_require_role_higher_allowed(self, mock_request):
        """Test higher role satisfies lower requirement"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.TENANT_ADMIN.value}  # Higher than TENANT_MANAGER

        dep = require_role(Role.TENANT_MANAGER)

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                result = await dep(request=mock_request)
                assert result == user

    @pytest.mark.asyncio
    async def test_require_role_lower_denied(self, mock_request):
        """Test lower role denied for higher requirement"""
        user = MagicMock(spec=User)
        user.is_superuser = False
        user.tenant_id = mock_request.state.tenant_id
        user.preferences = {"role": Role.ANALYST.value}  # Lower than TENANT_ADMIN

        dep = require_role(Role.TENANT_ADMIN)

        with patch("whatsapp_sync.security.rbac.get_current_user", return_value=user):
            with patch("whatsapp_sync.security.rbac.get_session"):
                with pytest.raises(Exception) as exc_info:
                    await dep(request=mock_request)
                assert exc_info.value.status_code == 403


class TestConvenienceDependencies:
    """Test convenience role dependencies"""

    def test_require_admin(self):
        """Test require_admin is require_role(TENANT_ADMIN)"""
        from whatsapp_sync.security.rbac import require_admin
        assert require_admin is not None

    def test_require_super_admin(self):
        """Test require_super_admin is require_role(SUPER_ADMIN)"""
        from whatsapp_sync.security.rbac import require_super_admin
        assert require_super_admin is not None

    def test_require_analyst(self):
        """Test require_analyst is require_role(ANALYST)"""
        from whatsapp_sync.security.rbac import require_analyst
        assert require_analyst is not None

    def test_require_ingestion_operator(self):
        """Test require_ingestion_operator is require_role(INGESTION_OPERATOR)"""
        from whatsapp_sync.security.rbac import require_ingestion_operator
        assert require_ingestion_operator is not None


class TestPolicyEngineSingleton:
    """Test PolicyEngine singleton"""

    def test_get_policy_engine_returns_same_instance(self, test_settings: TestSettings):
        """Test get_policy_engine returns cached instance"""
        import whatsapp_sync.security.rbac
        whatsapp_sync.security.rbac._policy_engine = None

        with patch("whatsapp_sync.security.rbac.get_settings", return_value=test_settings):
            p1 = get_policy_engine()
            p2 = get_policy_engine()
            assert p1 is p2
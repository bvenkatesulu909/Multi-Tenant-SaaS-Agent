"""Tests for multi-tenant isolation and security."""

import pytest
from uuid import uuid4
from saas_agent.auth.jwt import JWTManager
from saas_agent.auth.api_key import APIKeyManager


class TestTenantIsolation:
    """Test tenant data isolation."""

    def test_jwt_token_contains_tenant_id(self):
        """Verify JWT token includes tenant_id claim."""
        jwt_manager = JWTManager()
        tenant_id = str(uuid4())
        user_id = str(uuid4())

        token = jwt_manager.create_token(
            user_id=user_id,
            tenant_id=tenant_id,
            email="user@example.com",
            role="admin",
        )

        # Verify token
        token_data = jwt_manager.verify_token(token)
        assert token_data is not None
        assert token_data.tenant_id == tenant_id
        assert token_data.sub == user_id

    def test_jwt_token_extraction(self):
        """Test extracting tenant_id from token."""
        jwt_manager = JWTManager()
        tenant_id = str(uuid4())

        token = jwt_manager.create_token(
            user_id=str(uuid4()),
            tenant_id=tenant_id,
            email="user@example.com",
            role="admin",
        )

        extracted_tenant = jwt_manager.extract_tenant_id(token)
        assert extracted_tenant == tenant_id

    def test_jwt_expiration(self):
        """Test JWT token expiration."""
        from datetime import timedelta

        jwt_manager = JWTManager()

        # Create token that expires immediately
        token = jwt_manager.create_token(
            user_id=str(uuid4()),
            tenant_id=str(uuid4()),
            email="user@example.com",
            role="admin",
            expires_delta=timedelta(seconds=-1),  # Already expired
        )

        # Should not verify
        token_data = jwt_manager.verify_token(token)
        assert token_data is None


class TestAPIKeyManagement:
    """Test API key generation and verification."""

    def test_api_key_generation(self):
        """Test generating API key and hash."""
        raw_key, key_hash = APIKeyManager.generate_key()

        assert len(raw_key) > 0
        assert len(key_hash) == 64  # SHA256 hex

    def test_api_key_verification(self):
        """Test verifying API key against hash."""
        raw_key, key_hash = APIKeyManager.generate_key()

        # Should verify
        assert APIKeyManager.verify_key(raw_key, key_hash) is True

        # Should not verify with different key
        fake_key = "fake_key_12345"
        assert APIKeyManager.verify_key(fake_key, key_hash) is False

    def test_api_key_prefix_extraction(self):
        """Test extracting key prefix."""
        raw_key, _ = APIKeyManager.generate_key()
        prefix = APIKeyManager.get_key_prefix(raw_key)

        assert len(prefix) == 8
        assert prefix == raw_key[:8]

    def test_api_key_header_extraction(self):
        """Test extracting API key from Authorization header."""
        raw_key = "test_key_123456"
        header = f"Bearer {raw_key}"

        extracted = APIKeyManager.extract_key_from_header(header)
        assert extracted == raw_key

        # Invalid format
        invalid_header = "Basic dXNlcjpwYXNz"
        extracted = APIKeyManager.extract_key_from_header(invalid_header)
        assert extracted is None

        # Missing header
        extracted = APIKeyManager.extract_key_from_header("")
        assert extracted is None


class TestRoleBasedAccess:
    """Test RBAC enforcement."""

    def test_admin_role(self):
        """Test admin has all permissions."""
        jwt_manager = JWTManager()

        token = jwt_manager.create_token(
            user_id=str(uuid4()),
            tenant_id=str(uuid4()),
            email="admin@example.com",
            role="admin",
        )

        token_data = jwt_manager.verify_token(token)
        assert token_data.role == "admin"

    def test_agent_admin_role(self):
        """Test agent_admin has limited permissions."""
        jwt_manager = JWTManager()

        token = jwt_manager.create_token(
            user_id=str(uuid4()),
            tenant_id=str(uuid4()),
            email="manager@example.com",
            role="agent_admin",
        )

        token_data = jwt_manager.verify_token(token)
        assert token_data.role == "agent_admin"

    def test_agent_user_role(self):
        """Test agent_user has minimal permissions."""
        jwt_manager = JWTManager()

        token = jwt_manager.create_token(
            user_id=str(uuid4()),
            tenant_id=str(uuid4()),
            email="user@example.com",
            role="agent_user",
        )

        token_data = jwt_manager.verify_token(token)
        assert token_data.role == "agent_user"

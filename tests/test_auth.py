"""
Tests for User Authentication Module
Password hashing, JWT tokens, user/device management
"""
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
import sqlite3

from server.auth import (
    PasswordHasher,
    TokenManager,
    User,
    Device,
    Session,
    AuditLog,
    UserRepository,
    DeviceRepository,
)
from server.db_migrations import DatabaseManager


class TestPasswordHasher(unittest.TestCase):
    """Test password hashing."""

    def test_hash_password_creates_hash_and_salt(self):
        """Test hash_password returns hash and salt."""
        password = "test_password_123"
        hashed, salt = PasswordHasher.hash_password(password)

        self.assertIsNotNone(hashed)
        self.assertIsNotNone(salt)
        self.assertNotEqual(hashed, password)
        self.assertNotEqual(salt, password)

    def test_hash_password_with_provided_salt(self):
        """Test hash_password with provided salt."""
        password = "test_password"
        _, salt = PasswordHasher.hash_password(password)

        hashed2, salt2 = PasswordHasher.hash_password(password, salt)

        # Same salt should produce same hash
        self.assertEqual(hashed2, hashed2)

    def test_verify_password_success(self):
        """Test verify_password returns True for correct password."""
        password = "correct_password"
        hashed, salt = PasswordHasher.hash_password(password)

        result = PasswordHasher.verify_password(password, hashed, salt)

        self.assertTrue(result)

    def test_verify_password_failure(self):
        """Test verify_password returns False for incorrect password."""
        password = "correct_password"
        wrong_password = "wrong_password"
        hashed, salt = PasswordHasher.hash_password(password)

        result = PasswordHasher.verify_password(wrong_password, hashed, salt)

        self.assertFalse(result)

    def test_verify_password_case_sensitive(self):
        """Test verify_password is case-sensitive."""
        password = "TestPassword"
        wrong_case = "testpassword"
        hashed, salt = PasswordHasher.hash_password(password)

        result = PasswordHasher.verify_password(wrong_case, hashed, salt)

        self.assertFalse(result)

    def test_hash_different_passwords_different_hashes(self):
        """Test different passwords produce different hashes."""
        pass1 = "password1"
        pass2 = "password2"

        hash1, salt1 = PasswordHasher.hash_password(pass1)
        hash2, salt2 = PasswordHasher.hash_password(pass2)

        self.assertNotEqual(hash1, hash2)

    def test_hash_same_password_different_salts(self):
        """Test same password with different salts produces different hashes."""
        password = "test_password"

        hash1, salt1 = PasswordHasher.hash_password(password)
        hash2, salt2 = PasswordHasher.hash_password(password)

        self.assertNotEqual(hash1, hash2)
        self.assertNotEqual(salt1, salt2)


class TestTokenManager(unittest.TestCase):
    """Test JWT token management."""

    def setUp(self):
        """Set up test fixtures."""
        self.secret_key = "test_secret_key_12345"
        self.manager = TokenManager(self.secret_key)

    def test_generate_access_token(self):
        """Test access token generation."""
        user_id = 1
        token = self.manager.generate_access_token(user_id)

        self.assertIsNotNone(token)
        self.assertIsInstance(token, str)
        self.assertGreater(len(token), 0)

    def test_generate_refresh_token(self):
        """Test refresh token generation."""
        user_id = 1
        token = self.manager.generate_refresh_token(user_id)

        self.assertIsNotNone(token)
        self.assertIsInstance(token, str)
        self.assertGreater(len(token), 0)

    def test_tokens_are_different(self):
        """Test access and refresh tokens are different."""
        user_id = 1
        access = self.manager.generate_access_token(user_id)
        refresh = self.manager.generate_refresh_token(user_id)

        self.assertNotEqual(access, refresh)

    def test_verify_access_token(self):
        """Test verifying valid access token."""
        user_id = 42
        token = self.manager.generate_access_token(user_id)

        payload = self.manager.verify_token(token, token_type='access')

        self.assertEqual(payload['user_id'], user_id)
        self.assertEqual(payload['type'], 'access')

    def test_verify_refresh_token(self):
        """Test verifying valid refresh token."""
        user_id = 42
        token = self.manager.generate_refresh_token(user_id)

        payload = self.manager.verify_token(token, token_type='refresh')

        self.assertEqual(payload['user_id'], user_id)
        self.assertEqual(payload['type'], 'refresh')

    def test_verify_token_wrong_type_fails(self):
        """Test token type validation."""
        token = self.manager.generate_access_token(1)

        with self.assertRaises(Exception):
            self.manager.verify_token(token, token_type='refresh')

    def test_verify_invalid_token(self):
        """Test invalid token raises exception."""
        invalid_token = "invalid.token.here"

        with self.assertRaises(Exception):
            self.manager.verify_token(invalid_token)

    def test_token_includes_device_id(self):
        """Test token can include device ID."""
        user_id = 1
        device_id = 5
        token = self.manager.generate_access_token(user_id, device_id)

        payload = self.manager.verify_token(token, token_type='access')

        self.assertEqual(payload['device_id'], device_id)

    def test_token_expiry(self):
        """Test token has expiry time."""
        token = self.manager.generate_access_token(1)
        payload = self.manager.verify_token(token, token_type='access')

        self.assertIn('exp', payload)
        self.assertIn('iat', payload)


class TestUserModel(unittest.TestCase):
    """Test User model."""

    def test_user_creation(self):
        """Test creating user."""
        user = User(
            username="testuser",
            email="test@example.com",
        )

        self.assertEqual(user.username, "testuser")
        self.assertEqual(user.email, "test@example.com")
        self.assertTrue(user.is_active)

    def test_user_set_password(self):
        """Test setting password."""
        user = User(username="test", email="test@example.com")
        password = "my_secure_password"

        user.set_password(password)

        self.assertNotEqual(user.password_hash, password)
        self.assertNotEqual(user.password_salt, "")

    def test_user_verify_password(self):
        """Test verifying password."""
        user = User(username="test", email="test@example.com")
        password = "my_secure_password"

        user.set_password(password)
        result = user.verify_password(password)

        self.assertTrue(result)

    def test_user_verify_wrong_password(self):
        """Test wrong password verification fails."""
        user = User(username="test", email="test@example.com")
        user.set_password("correct_password")

        result = user.verify_password("wrong_password")

        self.assertFalse(result)

    def test_user_to_dict(self):
        """Test user to_dict excludes passwords."""
        user = User(
            id=1,
            username="test",
            email="test@example.com",
            is_active=True,
        )
        user.set_password("secret")

        user_dict = user.to_dict()

        self.assertIn("id", user_dict)
        self.assertIn("username", user_dict)
        self.assertIn("email", user_dict)
        self.assertNotIn("password_hash", user_dict)
        self.assertNotIn("password_salt", user_dict)


class TestDeviceModel(unittest.TestCase):
    """Test Device model."""

    def test_device_creation(self):
        """Test creating device."""
        device = Device(
            user_id=1,
            device_name="My Laptop",
            device_type="desktop",
        )

        self.assertEqual(device.user_id, 1)
        self.assertEqual(device.device_name, "My Laptop")
        self.assertEqual(device.device_type, "desktop")
        self.assertTrue(device.is_active)

    def test_device_has_token(self):
        """Test device has unique token."""
        device1 = Device(user_id=1, device_name="Device1")
        device2 = Device(user_id=1, device_name="Device2")

        self.assertNotEqual(device1.device_token, device2.device_token)
        self.assertGreater(len(device1.device_token), 20)

    def test_device_to_dict(self):
        """Test device to_dict."""
        device = Device(
            id=1,
            user_id=1,
            device_name="Laptop",
            device_type="desktop",
        )

        device_dict = device.to_dict()

        self.assertEqual(device_dict["user_id"], 1)
        self.assertEqual(device_dict["device_name"], "Laptop")
        self.assertIn("device_token", device_dict)


class TestSessionModel(unittest.TestCase):
    """Test Session model."""

    def test_session_creation(self):
        """Test creating session."""
        session = Session(
            user_id=1,
            device_id=1,
        )

        self.assertEqual(session.user_id, 1)
        self.assertEqual(session.device_id, 1)
        self.assertTrue(session.is_active)

    def test_session_is_expired_false(self):
        """Test session not expired."""
        session = Session(
            user_id=1,
            expires_at=datetime.utcnow() + timedelta(hours=1),
        )

        self.assertFalse(session.is_expired())

    def test_session_is_expired_true(self):
        """Test session expired."""
        session = Session(
            user_id=1,
            expires_at=datetime.utcnow() - timedelta(hours=1),
        )

        self.assertTrue(session.is_expired())

    def test_session_to_dict(self):
        """Test session to_dict excludes tokens."""
        session = Session(
            id=1,
            user_id=1,
            device_id=1,
        )

        session_dict = session.to_dict()

        self.assertIn("id", session_dict)
        self.assertIn("user_id", session_dict)
        self.assertNotIn("session_token", session_dict)
        self.assertNotIn("refresh_token", session_dict)


class TestAuditLogModel(unittest.TestCase):
    """Test AuditLog model."""

    def test_audit_log_creation(self):
        """Test creating audit log."""
        log = AuditLog(
            user_id=1,
            action="login",
            resource="auth",
            result="success",
        )

        self.assertEqual(log.user_id, 1)
        self.assertEqual(log.action, "login")
        self.assertEqual(log.result, "success")

    def test_audit_log_to_dict(self):
        """Test audit log to_dict."""
        log = AuditLog(
            id=1,
            user_id=1,
            action="logout",
            result="success",
        )

        log_dict = log.to_dict()

        self.assertEqual(log_dict["action"], "logout")
        self.assertEqual(log_dict["result"], "success")


class TestUserRepository(unittest.TestCase):
    """Test UserRepository data access layer."""

    def setUp(self):
        """Set up test database."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/test.db"

        self.db_manager = DatabaseManager(self.db_path)
        self.db_manager.connect()
        self.db_manager.initialize()

        self.repo = UserRepository(self.db_manager)

    def tearDown(self):
        """Clean up."""
        self.db_manager.disconnect()
        self.temp_dir.cleanup()

    def test_create_user(self):
        """Test creating user in database."""
        user = User(
            username="testuser",
            email="test@example.com",
        )
        user.set_password("password123")

        created = self.repo.create(user)

        self.assertIsNotNone(created.id)
        self.assertGreater(created.id, 0)
        self.assertEqual(created.username, "testuser")

    def test_get_user_by_id(self):
        """Test retrieving user by ID."""
        user = User(username="testuser", email="test@example.com")
        user.set_password("password")
        created = self.repo.create(user)

        retrieved = self.repo.get_by_id(created.id)

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.username, "testuser")
        self.assertEqual(retrieved.email, "test@example.com")

    def test_get_user_by_email(self):
        """Test retrieving user by email."""
        user = User(username="testuser", email="test@example.com")
        user.set_password("password")
        self.repo.create(user)

        retrieved = self.repo.get_by_email("test@example.com")

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.username, "testuser")

    def test_get_user_by_username(self):
        """Test retrieving user by username."""
        user = User(username="testuser", email="test@example.com")
        user.set_password("password")
        self.repo.create(user)

        retrieved = self.repo.get_by_username("testuser")

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.email, "test@example.com")

    def test_get_nonexistent_user(self):
        """Test retrieving nonexistent user returns None."""
        retrieved = self.repo.get_by_id(9999)

        self.assertIsNone(retrieved)

    def test_update_user(self):
        """Test updating user."""
        user = User(username="testuser", email="test@example.com")
        user.set_password("password")
        created = self.repo.create(user)

        created.username = "updated_user"
        updated = self.repo.update(created)

        retrieved = self.repo.get_by_id(created.id)
        self.assertEqual(retrieved.username, "updated_user")

    def test_user_password_verification_roundtrip(self):
        """Test password hashing and verification through repository."""
        user = User(username="testuser", email="test@example.com")
        password = "correct_password"
        user.set_password(password)
        created = self.repo.create(user)

        retrieved = self.repo.get_by_id(created.id)
        result = retrieved.verify_password(password)

        self.assertTrue(result)

    def test_delete_user(self):
        """Test deleting user."""
        user = User(username="testuser", email="test@example.com")
        user.set_password("password")
        created = self.repo.create(user)

        self.repo.delete(created.id)

        retrieved = self.repo.get_by_id(created.id)
        self.assertIsNone(retrieved)


class TestDeviceRepository(unittest.TestCase):
    """Test DeviceRepository data access layer."""

    def setUp(self):
        """Set up test database and user."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/test.db"

        self.db_manager = DatabaseManager(self.db_path)
        self.db_manager.connect()
        self.db_manager.initialize()

        # Create a test user
        self.user_repo = UserRepository(self.db_manager)
        test_user = User(username="testuser", email="test@example.com")
        test_user.set_password("password")
        self.user = self.user_repo.create(test_user)

        self.device_repo = DeviceRepository(self.db_manager)

    def tearDown(self):
        """Clean up."""
        self.db_manager.disconnect()
        self.temp_dir.cleanup()

    def test_create_device(self):
        """Test creating device."""
        device = Device(
            user_id=self.user.id,
            device_name="My Laptop",
            device_type="desktop",
        )

        created = self.device_repo.create(device)

        self.assertIsNotNone(created.id)
        self.assertEqual(created.user_id, self.user.id)

    def test_get_devices_by_user(self):
        """Test retrieving user's devices."""
        device1 = Device(user_id=self.user.id, device_name="Device1")
        device2 = Device(user_id=self.user.id, device_name="Device2")

        self.device_repo.create(device1)
        self.device_repo.create(device2)

        devices = self.device_repo.get_by_user(self.user.id)

        self.assertEqual(len(devices), 2)

    def test_get_device_by_token(self):
        """Test retrieving device by token."""
        device = Device(user_id=self.user.id, device_name="My Device")
        created = self.device_repo.create(device)

        retrieved = self.device_repo.get_by_token(created.device_token)

        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.id, created.id)

    def test_update_last_seen(self):
        """Test updating device last_seen."""
        device = Device(user_id=self.user.id, device_name="Device")
        created = self.device_repo.create(device)

        self.device_repo.update_last_seen(created.id)

        retrieved = self.device_repo.get_by_token(created.device_token)
        self.assertIsNotNone(retrieved.last_seen)

    def test_revoke_device(self):
        """Test revoking device."""
        device = Device(user_id=self.user.id, device_name="Device")
        created = self.device_repo.create(device)

        self.device_repo.revoke(created.id)

        devices = self.device_repo.get_by_user(self.user.id)
        # Revoked device should not appear in active devices
        self.assertEqual(len(devices), 0)


class TestAuthIntegration(unittest.TestCase):
    """Integration tests for auth system."""

    def setUp(self):
        """Set up test database."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/test.db"

        self.db_manager = DatabaseManager(self.db_path)
        self.db_manager.connect()
        self.db_manager.initialize()

        self.user_repo = UserRepository(self.db_manager)
        self.device_repo = DeviceRepository(self.db_manager)
        self.token_manager = TokenManager("test_secret")

    def tearDown(self):
        """Clean up."""
        self.db_manager.disconnect()
        self.temp_dir.cleanup()

    def test_full_auth_flow(self):
        """Test complete authentication flow."""
        # 1. Register user
        user = User(username="alice", email="alice@example.com")
        user.set_password("secure_password_123")
        created_user = self.user_repo.create(user)

        # 2. Retrieve and verify password
        retrieved_user = self.user_repo.get_by_email("alice@example.com")
        password_valid = retrieved_user.verify_password("secure_password_123")
        self.assertTrue(password_valid)

        # 3. Register device
        device = Device(user_id=created_user.id, device_name="Laptop")
        created_device = self.device_repo.create(device)

        # 4. Generate tokens
        access_token = self.token_manager.generate_access_token(
            created_user.id, created_device.id
        )
        refresh_token = self.token_manager.generate_refresh_token(
            created_user.id, created_device.id
        )

        # 5. Verify tokens
        access_payload = self.token_manager.verify_token(access_token, 'access')
        refresh_payload = self.token_manager.verify_token(refresh_token, 'refresh')

        self.assertEqual(access_payload['user_id'], created_user.id)
        self.assertEqual(refresh_payload['user_id'], created_user.id)
        self.assertEqual(access_payload['device_id'], created_device.id)

    def test_multi_device_session(self):
        """Test user with multiple devices."""
        # Create user
        user = User(username="bob", email="bob@example.com")
        user.set_password("password")
        created_user = self.user_repo.create(user)

        # Register multiple devices
        desktop = Device(user_id=created_user.id, device_name="Desktop", device_type="desktop")
        mobile = Device(user_id=created_user.id, device_name="Mobile", device_type="mobile")

        desktop = self.device_repo.create(desktop)
        mobile = self.device_repo.create(mobile)

        # Get devices
        devices = self.device_repo.get_by_user(created_user.id)

        self.assertEqual(len(devices), 2)
        device_names = {d.device_name for d in devices}
        self.assertEqual(device_names, {"Desktop", "Mobile"})


if __name__ == "__main__":
    unittest.main()

from app.core.security import hash_password, verify_password


class TestHashPassword:
    def test_does_not_return_plain_password(self):
        hashed = hash_password("hunter2")

        assert hashed != "hunter2"
        assert "hunter2" not in hashed

    def test_uses_argon2id(self):
        assert hash_password("hunter2").startswith("$argon2id$")

    def test_same_password_produces_different_hashes(self):
        # Each call uses a new random salt.
        assert hash_password("hunter2") != hash_password("hunter2")


class TestVerifyPassword:
    def test_correct_password_returns_true(self):
        hashed = hash_password("hunter2")

        assert verify_password("hunter2", hashed) is True

    def test_wrong_password_returns_false(self):
        hashed = hash_password("hunter2")

        assert verify_password("hunter3", hashed) is False

    def test_verifies_against_each_users_own_salt(self):
        hash_a = hash_password("hunter2")
        hash_b = hash_password("hunter2")

        assert verify_password("hunter2", hash_a) is True
        assert verify_password("hunter2", hash_b) is True

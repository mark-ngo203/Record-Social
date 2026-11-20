from pwdlib import PasswordHash

# Uses Argon2id with recommended settings. Each hash() call generates a fresh
# random salt and embeds algorithm, settings, and salt in the returned string.
password_hash = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a password for storage. Never store the plain password."""
    return password_hash.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Re-hash the typed password with the stored salt/settings and compare."""
    return password_hash.verify(plain_password, hashed_password)

import hashlib
import hmac

_ALGORITHM = "pbkdf2_sha256"
_ITERATIONS = 100_000


def hash_secret(secret: str, salt: str) -> str:
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        secret.encode("utf-8"),
        salt.encode("utf-8"),
        _ITERATIONS,
    ).hex()
    return f"{_ALGORITHM}${_ITERATIONS}${salt}${digest}"


def verify_secret(secret: str, stored: str) -> bool:
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != _ALGORITHM:
        return hmac.compare_digest(secret, stored)
    _, iter_str, salt, expected_hex = parts
    try:
        iterations = int(iter_str)
    except ValueError:
        return False
    actual_hex = hashlib.pbkdf2_hmac(
        "sha256",
        secret.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(actual_hex, expected_hex)

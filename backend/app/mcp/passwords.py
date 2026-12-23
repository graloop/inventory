# The connector's password, as a salted scrypt hash ("scrypt:N:r:p:salt:digest"),
# never stored in clear. Copied from the training app's security.py, but with ":"
# between the fields: Docker Compose reads "$salt" in a setting as a variable and
# leaves it out. A hash made before that, with "$", still works.
# Standard library only, no extra dependency.

import base64
import hashlib
import hmac
import secrets

_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1
_SALT_BYTES, _DIGEST_BYTES = 16, 32


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    """A new salted hash. The cost parameters are stored with it, so they can be
    raised later without breaking existing passwords."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=_DIGEST_BYTES
    )
    return f"scrypt:{_SCRYPT_N}:{_SCRYPT_R}:{_SCRYPT_P}:{_b64(salt)}:{_b64(digest)}"


def _read_hash(stored: str) -> tuple[int, int, int, bytes, bytes]:
    """N, r, p, salt and digest of a stored hash, with ":" or the older "$" between them.
    A ValueError says that a piece is missing or damaged."""
    scheme, n, r, p, salt, digest = stored.split(":" if ":" in stored else "$")
    fields = int(n), int(r), int(p), base64.b64decode(salt), base64.b64decode(digest)
    if scheme != "scrypt" or len(fields[3]) != _SALT_BYTES or len(fields[4]) != _DIGEST_BYTES:
        raise ValueError("not a complete scrypt hash")
    return fields


def is_complete_hash(stored: str) -> bool:
    """Whether a password could ever match it: a hash cut short or damaged refuses them all."""
    try:
        _read_hash(stored)
    except ValueError:
        return False
    return True


# Checked against when no hash is set, so the answer takes the same time either way.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def verify_password(password: str, stored: str | None) -> bool:
    """True when `password` matches `stored`. With no stored hash it still does
    the work and returns False."""
    if not stored:
        stored, ok = _DUMMY_HASH, False
    else:
        ok = True
    try:
        n, r, p, salt, digest = _read_hash(stored)
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=_DIGEST_BYTES)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, digest) and ok

"""Password hashing, session tokens and at-rest encryption of issuer keys."""

import base64
import hashlib
import hmac
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .config import get_settings

# BN254 scalar field (the field all circuit signals and challenges live in).
FIELD_SIZE = 21888242871839275222246405745257275088548364400416034343698204186575808495617
# BN254 base field (Groth16 elliptic-curve point coordinates live in this field).
BASE_FIELD_SIZE = 21888242871839275222246405745257275088696311157297823662689037894645226208583

_SCRYPT_N = 2**15
_SCRYPT_R = 8
_SCRYPT_P = 1
# Verified against when the account does not exist, so timing does not reveal it.
_DUMMY_HASH: str | None = None


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.encode())


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = Scrypt(salt=salt, length=32, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P).derive(
        password.encode()
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${_b64(salt)}${_b64(derived)}"


def verify_password(password: str, stored: str | None) -> bool:
    global _DUMMY_HASH
    if stored is None:
        if _DUMMY_HASH is None:
            _DUMMY_HASH = hash_password(secrets.token_hex(16))
        _check_password(password, _DUMMY_HASH)
        return False
    return _check_password(password, stored)


def _check_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, expected = stored.split("$")
        if scheme != "scrypt":
            return False
        derived = Scrypt(salt=_unb64(salt), length=32, n=int(n), r=int(r), p=int(p)).derive(
            password.encode()
        )
        return hmac.compare_digest(derived, _unb64(expected))
    except (ValueError, TypeError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def random_field_element() -> str:
    """Uniform 248-bit value: always a valid field element."""
    return str(secrets.randbits(248))


def new_receipt_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"PP-{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def _key_encryption_key() -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(), length=32, salt=None, info=b"proofpass/issuer-key/v1"
    ).derive(get_settings().secret_key.encode())


def encrypt_secret(plaintext: str, associated: str) -> str:
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(_key_encryption_key()).encrypt(nonce, plaintext.encode(), associated.encode())
    return _b64(nonce + sealed)


def decrypt_secret(ciphertext: str, associated: str) -> str:
    raw = _unb64(ciphertext)
    try:
        return (
            AESGCM(_key_encryption_key()).decrypt(raw[:12], raw[12:], associated.encode()).decode()
        )
    except InvalidTag as exc:
        raise RuntimeError("stored key cannot be decrypted (was SECRET_KEY changed?)") from exc


_EMAIL_RE = re.compile(
    r"^[^@\s]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?\.[A-Za-z]{2,}$"
)


def clean_email(value: str) -> str:
    """Single normalisation used everywhere emails are stored or compared."""
    value = value.strip().lower()
    if len(value) > 254 or not _EMAIL_RE.match(value):
        raise ValueError("Enter a valid email address")
    return value

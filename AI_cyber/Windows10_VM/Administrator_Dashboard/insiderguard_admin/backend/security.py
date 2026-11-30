import hashlib, secrets, uuid
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError, VerificationError
from config import get_settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def password_problems(password: str) -> list[str]:
    p = []
    if len(password) < 12: p.append("at least 12 characters")
    if password.lower() == password or password.upper() == password: p.append("mixed case")
    if not any(c.isdigit() for c in password): p.append("a digit")
    return p


def _secret() -> str:
    s = get_settings().secret_key
    if not s or len(s) < 32:
        raise RuntimeError("IG_SECRET_KEY must be set to a random value of at least 32 characters")
    return s


def create_token(admin_id: int):
    minutes = get_settings().token_minutes
    exp = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    jti = uuid.uuid4().hex
    token = jwt.encode({"sub": str(admin_id), "jti": jti, "exp": exp}, _secret(), algorithm="HS256")
    return token, jti, exp.replace(tzinfo=None)


def decode_token(token: str) -> dict:
    return jwt.decode(token, _secret(), algorithms=["HS256"])


def new_api_key() -> str:
    return "igk_" + secrets.token_urlsafe(32)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()  # keys are high-entropy random values

import hashlib, hmac, os, secrets, uuid
from datetime import datetime, timedelta, timezone
import jwt
from .config import settings

_ITER = 200_000


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, _ITER)
    return f"pbkdf2${_ITER}${salt.hex()}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        return False


def create_token(user_id: int) -> tuple[str, str, datetime]:
    jti = uuid.uuid4().hex
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.jwt_hours)
    tok = jwt.encode({"sub": str(user_id), "jti": jti, "exp": exp}, settings.jwt_secret, algorithm="HS256")
    return tok, jti, exp


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()

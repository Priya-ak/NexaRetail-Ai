"""Google Sign-In: verify a Google Identity Services ID token (RS256, signed by Google's published keys)."""
import jwt
from fastapi import HTTPException
from .config import settings

_JWKS = "https://www.googleapis.com/oauth2/v3/certs"
_client: jwt.PyJWKClient | None = None


def verify_google_token(credential: str) -> dict:
    """Returns {sub, email, email_verified, name}. Raises 503 if not configured, 401 if the token is invalid."""
    global _client
    if not settings.google_client_id:
        raise HTTPException(503, "Google sign-in is not configured (set GOOGLE_CLIENT_ID)")
    try:
        _client = _client or jwt.PyJWKClient(_JWKS, cache_keys=True)
        key = _client.get_signing_key_from_jwt(credential).key
        claims = jwt.decode(credential, key, algorithms=["RS256"], audience=settings.google_client_id,
                            options={"require": ["exp", "iss", "sub", "aud"]})
    except Exception:
        raise HTTPException(401, "Invalid Google credential")
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(401, "Invalid Google credential")
    return {"sub": claims["sub"], "email": (claims.get("email") or "").lower(),
            "email_verified": bool(claims.get("email_verified")), "name": claims.get("name") or claims.get("email", "")}

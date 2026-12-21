import logging
from threading import Lock
from time import monotonic
from uuid import UUID

import requests
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import settings

bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)
signing_keys_lock = Lock()
signing_keys = {}
signing_keys_loaded_at = None


def invalid_session():
    return HTTPException(status_code=401, detail="Your session has expired or is invalid.")


def verification_unavailable():
    return HTTPException(status_code=503, detail="Sign-in verification is temporarily unavailable.")


def get_signing_key(issuer: str, key_id: str):
    global signing_keys, signing_keys_loaded_at

    with signing_keys_lock:
        age = monotonic() - signing_keys_loaded_at if signing_keys_loaded_at is not None else None
        if age is None or age >= 300 or (key_id not in signing_keys and age >= 10):
            try:
                response = requests.get(f"{issuer}/.well-known/jwks.json", timeout=(2, 3))
                response.raise_for_status()
                signing_keys = {
                    key["kid"]: key for key in response.json()["keys"]
                    if isinstance(key, dict) and isinstance(key.get("kid"), str)
                }
                signing_keys_loaded_at = monotonic()
            except (requests.RequestException, KeyError, TypeError, ValueError) as error:
                logger.warning("Supabase signing keys unavailable: %s", type(error).__name__)
                raise verification_unavailable() from None

        if key_id not in signing_keys:
            raise invalid_session()
        return signing_keys[key_id]


def verify_legacy_session(issuer: str, token: str) -> str:
    try:
        response = requests.get(
            f"{issuer}/user",
            headers={
                "apikey": settings.supabase_publishable_key,
                "Authorization": f"Bearer {token}",
            },
            timeout=(2, 3),
        )
        if response.status_code in (401, 403):
            raise invalid_session()
        response.raise_for_status()
        user_id = response.json().get("id")
    except (requests.RequestException, TypeError, ValueError) as error:
        logger.warning("Legacy Supabase session lookup failed: %s", type(error).__name__)
        raise verification_unavailable() from None
    if not user_id:
        raise invalid_session()
    return user_id


def verify_jwt(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
) -> str:
    if not credentials:
        raise HTTPException(status_code=401, detail="Sign in to continue.")

    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    token = credentials.credentials
    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        raise invalid_session() from None

    algorithm = header.get("alg")
    if algorithm == "HS256":
        return verify_legacy_session(issuer, token)
    key_id = header.get("kid")
    if algorithm not in ("ES256", "RS256") or not isinstance(key_id, str) or not key_id:
        raise invalid_session()

    key = get_signing_key(issuer, key_id)
    if key.get("alg") != algorithm:
        raise invalid_session()
    try:
        claims = jwt.decode(
            token, key, algorithms=[algorithm], issuer=issuer, audience="authenticated",
            options={"require_exp": True, "require_iss": True, "require_aud": True, "require_sub": True},
        )
        if claims.get("role") != "authenticated":
            raise invalid_session()
        return str(UUID(claims["sub"]))
    except (JWTError, ValueError, TypeError):
        raise invalid_session() from None

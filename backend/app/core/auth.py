import requests
from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

bearer = HTTPBearer(auto_error=False)


def verify_jwt(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer),
) -> str:
    if not credentials:
        raise HTTPException(status_code=401, detail="Sign in to continue.")

    try:
        response = requests.get(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={
                "apikey": settings.supabase_publishable_key,
                "Authorization": f"Bearer {credentials.credentials}",
            },
            timeout=5,
        )
    except requests.RequestException:
        raise HTTPException(status_code=503, detail="Sign-in verification is unavailable.")

    if response.status_code in (401, 403):
        raise HTTPException(status_code=401, detail="Your session has expired.")
    if not response.ok:
        raise HTTPException(status_code=503, detail="Sign-in verification is unavailable.")

    user_id = response.json().get("id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Your session has expired.")
    return user_id

"""One shared service credential, never supplied in a URL."""
import os
from secrets import compare_digest

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


def require_token(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    expected = os.getenv("EH_SERVICE_TOKEN", "").strip()
    if not expected:
        raise HTTPException(503, "Запись отключена. Настройте EH_SERVICE_TOKEN")
    if not auth or not compare_digest(auth.credentials.encode(), expected.encode()):
        raise HTTPException(401, "Нужен сервисный токен", headers={"WWW-Authenticate": "Bearer"})


def guard_results(persist: bool = False, auth=Depends(bearer)):
    if persist:
        require_token(auth)

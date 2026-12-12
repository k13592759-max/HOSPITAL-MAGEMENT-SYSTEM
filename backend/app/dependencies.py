from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Role, User
from app.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    payload = decode_access_token(credentials.credentials)
    user_id = payload.get("sub") if payload else None
    user = db.get(User, user_id) if user_id else None
    if (
        user is None
        or not user.active
        or (payload or {}).get("hospital_id") != user.hospital_id
        or (get_settings().app_env == "production" and not user.verified)
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")
    if user.organization_type == "clinic":
        path_features = {
            "/api/ipd": "ipd",
            "/api/emergency": "emergency",
            "/api/radiology-ot": "ot",
            "/api/administration": "administration",
            "/api/pharmacy": "pharmacy",
            "/api/lab": "laboratory",
        }
        for prefix, feature in path_features.items():
            if request.url.path.startswith(prefix) and not user.hospital.features.get(feature, False):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This module is not enabled for the clinic workspace.")
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This role cannot perform this action.")
        return user

    return dependency


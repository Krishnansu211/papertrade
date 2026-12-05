from typing import Optional
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.models import User
from app.models.enums import Role, UserStatus
from app.repositories import user_repo

bearer = HTTPBearer(auto_error=False)   # in /docs click Authorize and paste the access_token


def get_current_user(creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds: raise AppError(401, "NOT_AUTHENTICATED", "Please log in.")
    data = decode_access_token(creds.credentials)
    user = user_repo.by_id(db, int(data["sub"]))
    if not user: raise AppError(401, "INVALID_TOKEN", "Invalid authentication token.")
    if user.status != UserStatus.ACTIVE: raise AppError(403, "ACCOUNT_BLOCKED", "This account is blocked.")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != Role.ADMIN: raise AppError(403, "FORBIDDEN", "Admin access required.")
    return user

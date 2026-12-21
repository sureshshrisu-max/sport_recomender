"""Anonymous accounts: a random bearer token, stored only as a hash.

This identifies a browser, not a person. There is no password, email or recovery.
"""

import hashlib
import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import User


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def optional_user(session: Annotated[Session, Depends(get_session)],
                  authorization: Annotated[str | None, Header()] = None) -> User | None:
    if authorization is None:
        return None
    scheme, _, token = authorization.partition(" ")
    user = None
    if scheme.lower() == "bearer" and token:
        user = session.scalar(select(User).where(User.token_hash == hash_token(token)))
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid token")
    return user


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user

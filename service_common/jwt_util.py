"""JWT issue/verify for client and gateway authentication."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import jwt

SECRET = os.getenv("TERMAI_JWT_SECRET", "change-me-in-production")
ALGORITHM = "HS256"
TTL_DAYS = int(os.getenv("TERMAI_JWT_TTL_DAYS", "7"))


def create_token(user_id: str, name: str) -> str:
    payload = {
        "sub": user_id,
        "name": name,
        "exp": datetime.now(timezone.utc) + timedelta(days=TTL_DAYS),
    }
    return jwt.encode(payload, SECRET, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=[ALGORITHM])

"""Internal service-to-service auth headers."""

from __future__ import annotations

import os

from fastapi import Header, HTTPException

INTERNAL_TOKEN = os.getenv("TERMAI_INTERNAL_TOKEN", "dev-internal-token")


def verify_internal(
    x_internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
) -> str:
    if x_internal_token != INTERNAL_TOKEN or not x_user_id:
        raise HTTPException(status_code=401, detail="Unauthorized internal request")
    return x_user_id.strip().lower()

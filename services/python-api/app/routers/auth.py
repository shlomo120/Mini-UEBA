"""Authentication endpoint (Phase 2). Called by php-web to log a user in against
Postgres. Token-gated (no user session exists yet)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..deps import require_internal

router = APIRouter(prefix="/api/v1", tags=["auth"])


class LoginBody(BaseModel):
    email: str
    password: str


@router.post("/auth/login")
def login(body: LoginBody, _: bool = Depends(require_internal)) -> dict:
    from ..services.auth import authenticate
    res = authenticate(body.email, body.password)
    if res is None:
        # Generic message for bad password AND unknown user — no enumeration.
        raise HTTPException(status_code=401, detail="invalid email or password")
    if res.get("error") == "locked":
        raise HTTPException(status_code=429, detail="too many failed attempts; try again later",
                            headers={"Retry-After": str(res.get("retry_after", 900))})
    if res.get("error") == "disabled":
        # Same generic message as bad credentials — a disabled account must not be
        # distinguishable from a wrong password (anti-enumeration).
        raise HTTPException(status_code=401, detail="invalid email or password")
    return res

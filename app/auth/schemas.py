from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.db.models.admin import AdminRole

LoginStatus = Literal["registered", "not_listed"]

class AdminOut(BaseModel):
    """Public representation of a preloaded admin

    ``firebase_uid`` is intentionally excluded: the frontend already has the
    Firebase user object and has no reason to see the UID in API responses.
    """
    id: str
    name: str
    email: EmailStr
    role: AdminRole
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)

class GoogleProfile(BaseModel):
    """Profile information taken from the verified Google-Firebase token"""
    name: str | None = None
    email: EmailStr
    picture: str | None = None

class LoginResponse(BaseModel):
    """Result of ``POST /admin/login``.

    ``status`` tells the frontend which screen to show next:
        - ``registered``: admin exists, ``user`` is populated.
        - ``not_listed``: admin is authenticated but not preloaded in the
          database.
    """
    status: LoginStatus
    user: AdminOut | None = None
    profile: GoogleProfile | None = None

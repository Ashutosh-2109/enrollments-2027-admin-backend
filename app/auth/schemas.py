from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr

from app.db.models.admin import AdminRole

LoginStatus = Literal["registered", "not_listed"]

class AdminOut(BaseModel):
    """The admin ID is the Firebase UID, so no second UID field is needed."""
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

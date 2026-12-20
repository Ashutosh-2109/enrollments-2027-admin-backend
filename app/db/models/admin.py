from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, EmailStr

AdminRole = Literal["admin", "god"]


class Admin(BaseModel):
    """
    Represents an administrator of the enrollments portal.

    Attributes:
        id: Unique identifier assigned to the admin (e.g., "001").
        name: Full name of the admin. Must not be empty.
        email: Admin's email address, validated using EmailStr.
        firebase_uid: Unique user identifier associated with Firebase authentication.
        created_at: Timestamp of which the object was created.
        last_modified_at: Timestamp of which the object was last modified at.
    """

    id: str
    name: str = Field(min_length=1)
    email: EmailStr
    role: AdminRole = "admin"
    firebase_uid: str | None = None

    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(
        str_strip_whitespace=True, extra="forbid", validate_assignment=True
    )

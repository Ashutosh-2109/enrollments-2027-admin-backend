from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, EmailStr


class User(BaseModel):
    """
    Represents a user registerd in the enrollments portal

    Attributes:
        id: Unique identifier assigned to the user (e.g., "001").
        name: Full name of the user. Must not be empty.
        reg_no: VIT registration number in the format 25BCE2349,
        email: Student's email address, validated using EmailStr.
        firebase_uid: Unique user identifier associated with Firebase authentication.
    """

    id: str
    name: str = Field(min_length=1)
    reg_no: str = Field(pattern=r"^\d{2}[A-Z]{3}\d{4}$")
    email: EmailStr
    firebase_uid: str

    model_config = ConfigDict(
        str_strip_whitespace=True, extra="forbid", validate_assignment=True
    )

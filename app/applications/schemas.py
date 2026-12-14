"""Request and response contracts for applicant application endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ApplicationStatus


class CreateApplicationRequest(BaseModel):
    """Select a catalog domain and subdomain in the current cycle."""

    domain: str = Field(min_length=1)
    subdomain: str = Field(min_length=1)

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class ApplicationOut(BaseModel):
    """An application owned by the authenticated user."""

    id: str
    cycle: int
    domain_code: str
    subdomain_code: str
    status: ApplicationStatus
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)

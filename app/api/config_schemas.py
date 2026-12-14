from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.db.models import RoundStatus


class SubdomainConfig(BaseModel):
    code: str
    name: str
    desc: str


class DomainConfig(BaseModel):
    code: str
    name: str
    desc: str
    subdomains: list[SubdomainConfig]


class ActiveRoundConfig(BaseModel):
    cycle: int
    number: int
    status: RoundStatus
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConfigFlags(BaseModel):
    enrollment_open: bool
    domain_selection_enabled: bool


class ConfigResponse(BaseModel):
    current_cycle: int | None
    ongoing_cycle: int | None
    flags: ConfigFlags
    domains: list[DomainConfig]
    active_round: ActiveRoundConfig | None


class HealthResponse(BaseModel):
    status: str
    database: str

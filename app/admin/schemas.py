from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import QuestionType, ResultStatus, RoundStatus

# Highest score the GSI4 leaderboard sort key can represent.
MAX_SCORE = 9999.9


class _Payload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class DomainWrite(_Payload):
    """Fields editable when creating or replacing a domain."""

    code: str = Field(min_length=1, pattern=r"^[^#]+$")
    name: str = Field(min_length=1)
    desc: str = ""


class DomainUpdate(_Payload):
    """Fields editable when replacing a domain; its code is fixed by the URL."""

    name: str = Field(min_length=1)
    desc: str = ""


class SubdomainWrite(_Payload):
    """Fields editable when creating or replacing a subdomain."""

    name: str = Field(min_length=1)
    desc: str = ""


class DomainOut(BaseModel):
    code: str
    name: str
    desc: str
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SubdomainOut(BaseModel):
    domain_code: str
    code: str
    name: str
    desc: str
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DomainDetailOut(DomainOut):
    subdomains: list[SubdomainOut]


class RoundUpdate(_Payload):
    """Payload for ``PUT /admin/round/{id}``."""

    status: RoundStatus


class RoundOut(BaseModel):
    """Admin representation of a round."""

    cycle: int
    number: int
    status: RoundStatus
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)


class QuestionUpdate(_Payload):
    """Payload for ``PUT /admin/question/{id}``; replaces the whole question.

    Rules that span several fields (MCQ options, timing) are enforced by the
    ``Question`` model.
    """

    type: QuestionType
    question: str = Field(min_length=1)
    options: dict[str, str] | None = None
    correct: str | None = None
    timed: bool = False
    time_seconds: int | None = Field(default=None, gt=0)


class QuestionCreate(QuestionUpdate):
    """Payload for ``POST /admin/question``."""

    round: int = Field(ge=1, le=99)
    subdomain: str = Field(min_length=1)


class AdminQuestionOut(BaseModel):
    """Admin representation of a question, including the answer key."""

    id: str
    cycle: int
    round_number: int
    subdomain_code: str
    type: QuestionType
    question: str
    options: dict[str, str] | None = None
    correct: str | None = None
    timed: bool
    time_seconds: int | None = None
    created_at: datetime
    last_modified_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ResultWrite(_Payload):
    """Payload for ``POST /admin/results/round/{id}/application/{id}``.

    There is no status field: a posted score is always pending until a cutoff
    is applied.
    """

    user_id: str = Field(min_length=1)
    score: float = Field(ge=0, le=MAX_SCORE, allow_inf_nan=False)


class AdminResultOut(BaseModel):
    """Admin representation of a round result.

    ``user_id`` and ``subdomain_code`` come from the application and are null
    if that application no longer exists.
    """

    cycle: int
    round_number: int
    application_id: str
    user_id: str | None
    subdomain_code: str | None
    score: float
    status: ResultStatus
    created_at: datetime
    last_modified_at: datetime


class CutoffRequest(_Payload):
    """Payload for ``POST /admin/results/round/{round_id}/apply-cutoff``."""

    subdomain: str = Field(min_length=1)
    cutoff: float = Field(ge=0, le=MAX_SCORE, allow_inf_nan=False)


class CutoffResponse(BaseModel):
    """Number of results set to each status by a cutoff.

    ``skipped`` counts results whose score was changed by someone else while
    the cutoff was running. They stay pending; apply the cutoff again.
    """

    round_number: int
    subdomain: str
    cutoff: float
    qualified: int
    disqualified: int
    skipped: int

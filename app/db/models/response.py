from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Response(BaseModel):
    """
    Represents a user's answer to a question

    Attributes:
        id: Identifier of the question being answered (e.g., "001").
            Matches the corresponding Question.id.
        cycle: Enrollment cycle year in which the response was submitted.
        round_number: Recruitment round associated with the response.
            Must be greater than or equal to 1.
        application_id: Identifier of the application submitting
            the response.
        response: Submitted answer represented as a string.
    """

    id: str
    cycle: int
    round_number: int = Field(ge=1)
    application_id: str
    response: str

    model_config = ConfigDict(
        str_strip_whitespace=True, extra="forbid", validate_assignment=True
    )

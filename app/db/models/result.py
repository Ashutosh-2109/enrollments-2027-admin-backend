from __future__ import annotations

from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field


class ResultStatus(StrEnum):
    """
    Represents the status of the result

    Values:
        QUALIFIED: The user has qualified the round
        DISQUALIFIED: The user has been disqualified from the round
    """

    QUALIFIED = "qualified"
    DISQUALIFIED = "disqualified"


class RoundResult(BaseModel):
    """
    Represents the outcome for a user in a particular round

    Attributes:
        cycle: Enrollment cycle year to which the result belongs.
        round_number: Recruitment round for which the result was generated.
            Must be greater than or equal to 1.
        application_id: Identifier of the application associated with
            the result.
        score: Numerical score achieved by the student.
            Must be greater than or equal to zero.
        status: Qualification outcome represented by ResultStatus.
            Can be QUALIFIED or DISQUALIFIED.
    """

    cycle: int
    round_number: int = Field(ge=1)
    application_id: str
    score: float = Field(ge=0)
    status: ResultStatus

    model_config = ConfigDict(
        str_strip_whitespace=True, extra="forbid", validate_assignment=True
    )

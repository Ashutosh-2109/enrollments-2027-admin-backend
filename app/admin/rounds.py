"""Round management rules for admins."""

from __future__ import annotations

from datetime import datetime, timezone

from app.admin.errors import AdminConflict, AdminResourceNotFound
from app.db import ConditionFailedError
from app.db.models import Round, RoundStatus
from app.db.repository import DomainsRepository, QuestionsRepository, RoundsRepository

# A round that has left draft may hold applicant activity, so it never returns.
_ALLOWED_TRANSITIONS = {
    RoundStatus.DRAFT: {RoundStatus.ACTIVE},
    RoundStatus.ACTIVE: {RoundStatus.CLOSED},
    RoundStatus.CLOSED: {RoundStatus.ACTIVE},
}


def get_round(cycle: int, number: int, rounds: RoundsRepository) -> Round:
    """Return a round, raising ``AdminResourceNotFound`` if it is missing."""
    round_ = rounds.get_round(cycle, number)
    if round_ is None:
        raise AdminResourceNotFound("round_not_found")
    return round_


def create_round(cycle: int, number: int, rounds: RoundsRepository) -> Round:
    """Create a round as a draft."""
    now = datetime.now(timezone.utc)
    try:
        return rounds.create_round(
            Round(cycle=cycle, number=number, created_at=now, last_modified_at=now)
        )
    except ConditionFailedError as exc:
        raise AdminConflict("round_already_exists") from exc


def update_round_status(
    cycle: int, number: int, status: RoundStatus, rounds: RoundsRepository
) -> Round:
    """Move a round through draft -> active -> closed, or reopen a closed round.

    Only one round per cycle may be active. This is checked before the write,
    so two admins activating different rounds at the same instant could still
    both succeed.
    """
    round_ = get_round(cycle, number, rounds)
    if round_.status is status:
        return round_
    if status not in _ALLOWED_TRANSITIONS[round_.status]:
        raise AdminConflict("invalid_status_transition")
    if status is RoundStatus.ACTIVE and any(
        other.status is RoundStatus.ACTIVE for other in rounds.get_rounds(cycle)
    ):
        raise AdminConflict("another_round_active")

    round_.status = status
    try:
        return rounds.update_round(round_)
    except ConditionFailedError as exc:
        raise AdminResourceNotFound("round_not_found") from exc


def delete_round(
    cycle: int,
    number: int,
    rounds: RoundsRepository,
    questions: QuestionsRepository,
    domains: DomainsRepository,
) -> None:
    """Delete a draft round that has no questions."""
    round_ = get_round(cycle, number, rounds)
    if round_.status is not RoundStatus.DRAFT:
        raise AdminConflict("round_not_draft")
    for code in {subdomain.code for subdomain in domains.get_subdomains()}:
        if questions.get_questions_for_subdomain(cycle, number, code):
            raise AdminConflict("round_has_questions")
    try:
        rounds.delete_round(cycle, number)
    except ConditionFailedError as exc:
        raise AdminConflict("round_not_draft") from exc

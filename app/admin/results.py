"""Result management rules for admins.

Expected order: close the round, post scores, apply a cutoff for each
subdomain, then publish the round through the app flags.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.admin.errors import AdminConflict, AdminResourceNotFound
from app.admin.questions import require_subdomain
from app.admin.rounds import get_round
from app.admin.schemas import AdminResultOut, CutoffRequest, CutoffResponse, ResultWrite
from app.db import ConditionFailedError
from app.db.models import Application, ResultStatus, RoundResult, RoundStatus
from app.db.repository import (
    ApplicationsRepository,
    DomainsRepository,
    ResultsRepository,
    RoundsRepository,
    UsersRepository,
)


def _to_out(result: RoundResult, application: Application | None) -> AdminResultOut:
    """Combine a result with the applicant details held by its application."""
    return AdminResultOut(
        **result.model_dump(),
        user_id=application.user_id if application else None,
        subdomain_code=application.subdomain_code if application else None,
    )


def _require_closed_round(cycle: int, number: int, rounds: RoundsRepository) -> None:
    if get_round(cycle, number, rounds).status is not RoundStatus.CLOSED:
        raise AdminConflict("round_not_closed")


def post_result(
    cycle: int,
    round_number: int,
    application_id: str,
    payload: ResultWrite,
    rounds: RoundsRepository,
    applications: ApplicationsRepository,
    results: ResultsRepository,
) -> AdminResultOut:
    """Record a score, replacing any earlier one and resetting it to pending."""
    _require_closed_round(cycle, round_number, rounds)
    application = applications.get_application(payload.user_id, cycle, application_id)
    if application is None:
        raise AdminResourceNotFound("application_not_found")

    now = datetime.now(timezone.utc)
    result = RoundResult(
        cycle=cycle,
        round_number=round_number,
        application_id=application_id,
        score=payload.score,
        status=ResultStatus.PENDING,
        created_at=now,
        last_modified_at=now,
    )
    existing = results.get_result(cycle, round_number, application_id)
    if existing is None:
        try:
            return _to_out(
                results.create_result(result, application.user_id), application
            )
        except ConditionFailedError:
            # Another admin posted the first score in the meantime; replace it.
            existing = results.get_result(cycle, round_number, application_id)
    if existing is not None:
        result.created_at = existing.created_at
    return _to_out(results.update_result(result, application.user_id), application)


def list_round_results(
    cycle: int,
    round_number: int,
    rounds: RoundsRepository,
    applications: ApplicationsRepository,
    results: ResultsRepository,
) -> list[AdminResultOut]:
    """Return the round leaderboard, highest score first."""
    get_round(cycle, round_number, rounds)
    by_id = {app.id: app for app in applications.get_applications_by_cycle(cycle)}
    # GSI4 orders by score rounded to one decimal; sort again by the exact score.
    ranked = sorted(
        results.get_results_for_round(cycle, round_number),
        key=lambda result: result.score,
        reverse=True,
    )
    return [_to_out(result, by_id.get(result.application_id)) for result in ranked]


def get_user_round_results(
    cycle: int,
    round_number: int,
    user_id: str,
    rounds: RoundsRepository,
    users: UsersRepository,
    applications: ApplicationsRepository,
    results: ResultsRepository,
) -> list[AdminResultOut]:
    """Return a user's results in a round, one per application that has a score."""
    get_round(cycle, round_number, rounds)
    if users.get_user(user_id) is None:
        raise AdminResourceNotFound("user_not_found")
    by_id = {
        app.id: app for app in applications.get_applications_from_user(user_id, cycle)
    }
    return [
        _to_out(result, by_id.get(result.application_id))
        for result in results.get_results_from_user(user_id, cycle)
        if result.round_number == round_number
    ]


def apply_cutoff(
    cycle: int,
    round_number: int,
    payload: CutoffRequest,
    rounds: RoundsRepository,
    domains: DomainsRepository,
    applications: ApplicationsRepository,
    results: ResultsRepository,
) -> CutoffResponse:
    """Qualify every scored application in a subdomain with ``score >= cutoff``.

    The rest are disqualified. Applications without a result are untouched.
    Applying a cutoff again replaces the earlier outcome, so a run that fails
    part-way can simply be repeated.
    """
    _require_closed_round(cycle, round_number, rounds)
    require_subdomain(payload.subdomain, domains)
    application_ids = {
        app.id
        for app in applications.get_applications_by_domain(
            cycle, subdomain_code=payload.subdomain
        )
    }

    qualified = disqualified = skipped = 0
    for result in results.get_latest_results_for_round(cycle, round_number):
        if result.application_id not in application_ids:
            continue
        passed = result.score >= payload.cutoff
        status = ResultStatus.QUALIFIED if passed else ResultStatus.DISQUALIFIED
        try:
            results.update_result_status(result, status)
        except ConditionFailedError:
            skipped += 1
            continue
        if passed:
            qualified += 1
        else:
            disqualified += 1

    return CutoffResponse(
        round_number=round_number,
        subdomain=payload.subdomain,
        cutoff=payload.cutoff,
        qualified=qualified,
        disqualified=disqualified,
        skipped=skipped,
    )

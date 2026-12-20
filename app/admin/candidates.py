"""Join student profiles to their applications in the selected recruitment cycle."""

from collections import defaultdict

from pydantic import BaseModel

from app.admin.applications import matches_application, matching_applications
from app.admin.errors import AdminResourceNotFound
from app.admin.pagination import PageParams, paginate
from app.admin.users import UserOut
from app.db.models import Application, ApplicationStatus, User
from app.db.repository import ApplicationsRepository, UsersRepository


class Candidate(BaseModel):
    user_id: str
    cycle: int
    user: UserOut | None
    applications: list[Application]


def _candidate(
    cycle: int, user_id: str, user: User | None, records: list[Application]
) -> Candidate:
    return Candidate(
        user_id=user_id,
        cycle=cycle,
        user=UserOut.model_validate(user) if user else None,
        applications=sorted(records, key=lambda record: record.id),
    )


def list_candidates(
    cycle: int,
    params: PageParams,
    applications: ApplicationsRepository,
    users: UsersRepository,
    domain: str | None,
    subdomain: str | None,
    status: ApplicationStatus | None,
) -> dict:
    records = matching_applications(cycle, applications, domain, subdomain, status)

    # Search can match profile fields. Otherwise only read profiles on the page.
    profiles = users.get_users_by_ids({a.user_id for a in records}) if params.q else None
    grouped: dict[str, list[Application]] = defaultdict(list)
    for record in records:
        if profiles is None or matches_application(params.q, record, profiles.get(record.user_id)):
            grouped[record.user_id].append(record)

    page = paginate(sorted(grouped), params)
    if profiles is None:
        profiles = users.get_users_by_ids(set(page["items"]))
    page["items"] = [
        _candidate(cycle, user_id, profiles.get(user_id), grouped[user_id])
        for user_id in page["items"]
    ]
    return page


def get_candidate(
    cycle: int, user_id: str, applications: ApplicationsRepository, users: UsersRepository
) -> Candidate:
    user = users.get_user(user_id)
    records = applications.get_applications_from_user(user_id, cycle)
    if user is None and not records:
        raise AdminResourceNotFound("user_not_found")
    return _candidate(cycle, user_id, user, records)

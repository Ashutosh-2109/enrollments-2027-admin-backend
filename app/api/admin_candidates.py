"""Admin-only candidate directory grouped by student."""

from fastapi import APIRouter, Depends

from app.admin import candidates as service
from app.admin.candidates import Candidate
from app.admin.errors import http_errors
from app.admin.pagination import CodeFilter, Identifier, Page, PageParams
from app.auth.dependencies import get_current_admin
from app.config import Settings
from app.db.models import ApplicationStatus
from app.db.repository import ApplicationsRepository, UsersRepository
from app.dependencies import (
    get_applications_repository,
    get_runtime_settings,
    get_users_repository,
)

router = APIRouter(
    prefix="/admin/candidates",
    tags=["admin-candidates"],
    dependencies=[Depends(get_current_admin)],
)


@router.get("", response_model=Page[Candidate], summary="List current candidates by student")
def list_candidates(
    domain: CodeFilter = None,
    subdomain: CodeFilter = None,
    status: ApplicationStatus | None = None,
    params: PageParams = Depends(),
    settings: Settings = Depends(get_runtime_settings),
    applications: ApplicationsRepository = Depends(get_applications_repository),
    users: UsersRepository = Depends(get_users_repository),
) -> dict:
    """Return one row per student with matching applications, ordered by user ID.

    Search includes profile details. Filters apply to each application before
    grouping, so the total counts students and each row contains only matches.
    """
    with http_errors():
        return service.list_candidates(
            settings.current_cycle, params, applications, users, domain, subdomain, status
        )


@router.get(
    "/{user_id}",
    response_model=Candidate,
    summary="Review a candidate's profile and applications",
)
def get_candidate(
    user_id: Identifier,
    settings: Settings = Depends(get_runtime_settings),
    applications: ApplicationsRepository = Depends(get_applications_repository),
    users: UsersRepository = Depends(get_users_repository),
) -> Candidate:
    """Include all applications in the current cycle, even if the profile is missing.

    Preloaded students who have yet to apply have an empty applications list.
    """
    with http_errors():
        return service.get_candidate(settings.current_cycle, user_id, applications, users)

"""Authenticated application selection routes."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.applications.schemas import ApplicationOut, CreateApplicationRequest
from app.applications.service import (
    ApplicationAccessDenied, ApplicationConflict, InvalidApplication,
    create_application,
)
from app.auth.dependencies import get_current_user
from app.config import Settings, get_settings
from app.db import DatabaseError
from app.db.models import User
from app.db.repository import (
    ApplicationsRepository, DomainsRepository,
)
from app.dependencies import (
    get_applications_repository, get_domains_repository,
)

router = APIRouter(tags=["applications"])


@router.get("/application", response_model=list[ApplicationOut], summary="List my applications")
def list_applications_endpoint(
    user: User = Depends(get_current_user),
    applications: ApplicationsRepository = Depends(get_applications_repository),
) -> list[ApplicationOut]:
    """Return all applications owned by the signed-in user, including status."""
    try:
        return [ApplicationOut.model_validate(app) for app in applications.get_applications_from_user(user.id)]
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail="database_unavailable") from exc


@router.post("/application", response_model=ApplicationOut, status_code=status.HTTP_201_CREATED,
             summary="Create my application")
def create_application_endpoint(
    payload: CreateApplicationRequest,
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    applications: ApplicationsRepository = Depends(get_applications_repository),
    domains: DomainsRepository = Depends(get_domains_repository),
) -> ApplicationOut:
    """Create a current-cycle application; reject disabled selection or duplicates.

    Returns 201 on creation, 400 for an invalid catalog selection, 403 when
    enrollment or selection is disabled, and 409 for a duplicate application.
    User identity, cycle, status, ID, and timestamps are assigned by the server.
    """
    try:
        return create_application(user, payload, settings, applications, domains)
    except ApplicationAccessDenied as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ApplicationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except InvalidApplication as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DatabaseError as exc:
        raise HTTPException(status_code=503, detail="database_unavailable") from exc

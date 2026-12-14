"""Application management for authenticated applicants."""

from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from app.applications.schemas import (
    ApplicationOut, CreateApplicationRequest,
)
from app.config import Settings
from app.db import ConditionFailedError
from app.db.models import Application, User
from app.db.repository import (
    ApplicationsRepository, DomainsRepository,
)


class ApplicationAccessDenied(Exception):
    """Enrollment or selection settings prohibit the operation."""


class ApplicationConflict(Exception):
    """The user already has an application for the selected subdomain."""




class InvalidApplication(Exception):
    """The selection does not match the domain catalog."""


def create_application(
    user: User,
    payload: CreateApplicationRequest,
    settings: Settings,
    applications: ApplicationsRepository,
    domains: DomainsRepository,
) -> ApplicationOut:
    """Validate the current-cycle selection and persist a new application.

    A deterministic ID makes concurrent creates for the same user, cycle,
    and subdomain contend on the same conditional DynamoDB write.
    """
    if not settings.enrollment_open:
        raise ApplicationAccessDenied("enrollment_closed")
    if not settings.domain_selection_enabled:
        raise ApplicationAccessDenied("domain_selection_disabled")
    if domains.get_domain(payload.domain) is None:
        raise InvalidApplication("invalid_domain")
    if domains.get_subdomain(payload.domain, payload.subdomain) is None:
        raise InvalidApplication("invalid_subdomain")

    existing = applications.get_applications_from_user(user.id, settings.current_cycle)
    if any(app.subdomain_code == payload.subdomain for app in existing):
        raise ApplicationConflict("application_already_exists")

    now = datetime.now(timezone.utc)
    application = Application(
        id=uuid5(NAMESPACE_URL, repr((user.id, settings.current_cycle, payload.subdomain))).hex,
        user_id=user.id,
        cycle=settings.current_cycle,
        domain_code=payload.domain,
        subdomain_code=payload.subdomain,
        created_at=now,
        last_modified_at=now,
    )
    try:
        saved = applications.create_application(application)
    except ConditionFailedError as exc:
        raise ApplicationConflict("application_already_exists") from exc
    except ValueError as exc:
        # The repository also checks legacy applications with arbitrary IDs.
        # Re-read to distinguish a duplicate from invalid stored data.
        if any(
            app.subdomain_code == payload.subdomain
            for app in applications.get_applications_from_user(user.id, settings.current_cycle)
        ):
            raise ApplicationConflict("application_already_exists") from exc
        raise
    return ApplicationOut.model_validate(saved)

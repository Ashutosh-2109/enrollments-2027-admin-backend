"""Business logic for the admin domain and subdomain catalog endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from app.admin.errors import AdminConflict, AdminResourceNotFound
from app.admin.schemas import DomainUpdate, DomainWrite, SubdomainWrite
from app.db import ConditionFailedError
from app.db.models import Domain, Subdomain
from app.db.repository import DomainsRepository


def list_domains(domains: DomainsRepository) -> list[dict]:
    """Return domains with their child subdomains."""
    children: dict[str, list[Subdomain]] = {}
    for subdomain in domains.get_subdomains():
        children.setdefault(subdomain.domain_code, []).append(subdomain)
    return [
        {**domain.model_dump(), "subdomains": children.get(domain.code, [])}
        for domain in domains.get_domains()
    ]


def get_domain(code: str, domains: DomainsRepository) -> dict:
    """Return a domain and its subdomains."""
    domain = domains.get_domain(code)
    if domain is None:
        raise AdminResourceNotFound("domain_not_found")
    return {**domain.model_dump(), "subdomains": domains.get_subdomains(code)}


def create_domain(payload: DomainWrite, domains: DomainsRepository) -> Domain:
    now = datetime.now(timezone.utc)
    domain = Domain(**payload.model_dump(), created_at=now, last_modified_at=now)
    try:
        return domains.create_domain(domain)
    except ConditionFailedError as exc:
        raise AdminConflict("domain_already_exists") from exc


def update_domain(code: str, payload: DomainUpdate, domains: DomainsRepository) -> Domain:
    current = domains.get_domain(code)
    if current is None:
        raise AdminResourceNotFound("domain_not_found")
    updated = Domain(
        code=code,
        **payload.model_dump(),
        created_at=current.created_at,
        last_modified_at=current.last_modified_at,
    )
    try:
        return domains.update_domain(updated)
    except ConditionFailedError as exc:
        raise AdminResourceNotFound("domain_not_found") from exc


def delete_domain(code: str, domains: DomainsRepository) -> None:
    if domains.get_domain(code) is None:
        raise AdminResourceNotFound("domain_not_found")
    if domains.get_subdomains(code):
        raise AdminConflict("domain_has_subdomains")
    try:
        domains.delete_domain(code)
    except ConditionFailedError as exc:
        raise AdminResourceNotFound("domain_not_found") from exc


def create_subdomain(
    domain_code: str, code: str, payload: SubdomainWrite, domains: DomainsRepository
) -> Subdomain:
    if domains.get_domain(domain_code) is None:
        raise AdminResourceNotFound("domain_not_found")
    # Questions, scores and cutoffs use the child code without the parent.
    if any(sub.code == code for sub in domains.get_subdomains()):
        raise AdminConflict("subdomain_already_exists")
    now = datetime.now(timezone.utc)
    subdomain = Subdomain(
        domain_code=domain_code,
        code=code,
        **payload.model_dump(),
        created_at=now,
        last_modified_at=now,
    )
    try:
        return domains.create_subdomain(subdomain)
    except ConditionFailedError as exc:
        raise AdminConflict("subdomain_already_exists") from exc


def get_subdomain(domain_code: str, code: str, domains: DomainsRepository) -> Subdomain:
    subdomain = domains.get_subdomain(domain_code, code)
    if subdomain is None:
        raise AdminResourceNotFound("subdomain_not_found")
    return subdomain


def update_subdomain(
    domain_code: str, code: str, payload: SubdomainWrite, domains: DomainsRepository
) -> Subdomain:
    current = get_subdomain(domain_code, code, domains)
    updated = Subdomain(
        domain_code=domain_code,
        code=code,
        **payload.model_dump(),
        created_at=current.created_at,
        last_modified_at=current.last_modified_at,
    )
    try:
        return domains.update_subdomain(updated)
    except ConditionFailedError as exc:
        raise AdminResourceNotFound("subdomain_not_found") from exc


def delete_subdomain(domain_code: str, code: str, domains: DomainsRepository) -> None:
    get_subdomain(domain_code, code, domains)
    if domains.subdomain_in_use(domain_code, code):
        raise AdminConflict("subdomain_in_use")
    try:
        domains.delete_subdomain(domain_code, code)
    except ConditionFailedError as exc:
        raise AdminResourceNotFound("subdomain_not_found") from exc

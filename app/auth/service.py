from __future__ import annotations

from app.auth.dependencies import FirebaseClaims
from app.auth.schemas import (
    AdminOut,
    GoogleProfile,
    LoginResponse,
)
from app.db.models import Admin
from app.db.repository import AdminsRepository

from fastapi import HTTPException, status


def login_admin(claims: FirebaseClaims, admins: AdminsRepository) -> LoginResponse:
    """Resolve a verified Firebase admin to a login response.

    Admins are preloaded in DynamoDB; there is no self-registration or
    onboarding flow.

    Args:
        claims: the firebase claims
        admins: the AdminsRepository to check if the admin exists

    Returns:
        LoginResponse: ``registered`` with the admin profile when preloaded,
        otherwise ``not_listed`` with the Google profile prefilled.
    """
    admin = admins.get_admin(claims.uid)
    if admin is None:
        return LoginResponse(
            status="not_listed",
            profile=GoogleProfile(
                name=claims.name,
                email=claims.email,
                picture=claims.picture,
            ),
        )

    return LoginResponse(
        status="registered",
        user=AdminOut.model_validate(admin),
    )

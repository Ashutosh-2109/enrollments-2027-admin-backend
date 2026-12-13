from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Attr

from app.auth.dependencies import FirebaseClaims
from app.auth.schemas import (
    GoogleProfile,
    LoginResponse,
    RegisterRequest,
    UserOut,
)
from app.db import ConditionFailedError, Database, DatabaseError
from app.db.models import User
from app.db.repository import UsersRepository

USERNAME_LOCK_PREFIX = "UNIQUE#USERNAME#"
REG_NO_LOCK_PREFIX = "UNIQUE#REGNO#"
LOCK_SK = "UNIQUE"

class RegistrationConflict(Exception):
    """Raised when a unique registration field is already taken."""

@dataclass(frozen=True)
class RegisterResult:
    """Outcome of a registration attempt

    Attributes:
        user: the User object if it is created
        created: whether or not the user was created
    """
    user: User
    created: bool


def login(claims: FirebaseClaims, users: UsersRepository) -> LoginResponse:
    """Resolve a verified Firebase user to a login response.

    Args:
        claims: the firebase claims
        users: the UsersRepository to check if the user exists

    Returns:
        ``registration_required`` when no profile exists yet; this is the
        frontend's signal to show the onboarding form.
    """
    user = users.get_user(claims.uid)
    if user is None:
        return LoginResponse(
            status="not_listed",
            profile=GoogleProfile(
                name=claims.name,
                email=claims.email,
                picture=claims.picture,
            ),
        )

    if user.username is None and user.mobile_no is None:
        return LoginResponse(
            status="registration_required",
            profile=GoogleProfile(
                name=claims.name,
                email=claims.email,
                picture=claims.picture,
            ),
        )

    return LoginResponse(
        status="registered",
        user=UserOut.model_validate(user),
    )

def register_user(
    payload: RegisterRequest,
    claims: FirebaseClaims,
    users: UsersRepository,
) -> RegisterResult:
    """Create a user profile for a verified Firebase user.
    
        Args:
        payload: Registration details, including username, registration number, 
            optional name, and mobile number.
        claims: Verified Firebase authentication claims containing the user's 
            UID, email, and optional display name.
        users: Repository used to retrieve and create user profiles and manage 
            registration locks.

    Returns:
        RegisterResult: The registered user profile and a boolean indicating
            whether a new profile was created. Returns ``created=False`` if
            the user was already registered.

    Raises:
        HTTPException: 409 if username or reg_no is taken; the API layer maps
        ``RegistrationConflict`` to the appropriate error response.
    """
    existing = users.get_user(claims.uid)
    if existing is not None:
        return RegisterResult(user=existing, created=False)

    db = users.db
    created_locks: list[str] = []
    keep_locks = False

    try:
        username_lock = f"{USERNAME_LOCK_PREFIX}{payload.username}"
        acquired, created = db.acquire_lock(username_lock, LOCK_SK, claims.uid)
        if created:
            created_locks.append(username_lock)
        if not acquired:
            raise RegistrationConflict("username_taken")

        reg_no_lock = f"{REG_NO_LOCK_PREFIX}{payload.reg_no}"
        acquired, created = db.acquire_lock(reg_no_lock, LOCK_SK, claims.uid)
        if created:
            created_locks.append(reg_no_lock)
        if not acquired:
            raise RegistrationConflict("reg_no_taken")

        now = datetime.now(timezone.utc)
        name = (
            (payload.name or claims.name or "").strip()
            or claims.email.split("@", 1)[0]
        )

        user = User(
            id=claims.uid,
            username=payload.username,
            name=name,
            reg_no=payload.reg_no,
            email=claims.email,
            mobile_no=payload.mobile_no,
            firebase_uid=claims.uid,
            created_at=now,
            last_modified_at=now,
        )

        users.create_user(user)
        keep_locks = True
        return RegisterResult(user=user, created=True)

    except ConditionFailedError as e:
        existing = users.get_user(claims.uid)
        if existing is not None:
            keep_locks = True
            return RegisterResult(user=existing, created=False)

        raise RegistrationConflict("already_registered") from e

    finally:
        if not keep_locks:
            for lock_pk in created_locks:
                db.release_lock(lock_pk, LOCK_SK, claims.uid)


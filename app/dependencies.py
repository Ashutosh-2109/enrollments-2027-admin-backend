from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.db import Database
from app.db.repository import UsersRepository


@lru_cache
def get_database() -> Database:
    """
    Gets the Database class instance

    The instance is supposed to be a singleton and shared across
    all repository classes
    """
    return Database()


def get_users_repository(
    db: Annotated[Database, Depends(get_database)],
) -> UsersRepository:
    """
    Provides a UsersRepository bound to the shared Database instance
    """
    return UsersRepository(db)

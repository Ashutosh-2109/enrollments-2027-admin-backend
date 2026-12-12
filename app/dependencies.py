from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from db import Database


@lru_cache
def get_database() -> Database:
    """
    Gets the Database class instance

    The instance is supposed to be a singleton and shared across
    all repository classes
    """
    return Database()

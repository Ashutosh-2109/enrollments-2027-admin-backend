"""Aggregate profile totals for the admin dashboard."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.auth.dependencies import get_current_admin
from app.db import DatabaseError
from app.db.repository import AdminsRepository
from app.dependencies import get_admins_repository

router = APIRouter(
    prefix="/admin",
    tags=["admin-counts"],
    dependencies=[Depends(get_current_admin)],
)


class ProfileCounts(BaseModel):
    students: int
    admins: int


@router.get("/counts", response_model=ProfileCounts, summary="Count student and admin profiles")
def profile_counts(admins: AdminsRepository = Depends(get_admins_repository)):
    """Return global profile totals, independent of the current enrollment cycle."""
    try:
        return admins.profile_counts()
    except DatabaseError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "database_unavailable") from exc

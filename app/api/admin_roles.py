"""Manage roles on existing preloaded administrators."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.admin.errors import AdminConflict, AdminResourceNotFound, http_errors
from app.admin.pagination import Identifier
from app.auth.dependencies import require_god
from app.auth.schemas import AdminOut
from app.db import ConditionFailedError
from app.db.models import Admin
from app.db.models.admin import AdminRole
from app.db.repository import AdminsRepository
from app.dependencies import get_admins_repository

router = APIRouter(prefix="/admin/admins", tags=["admin-roles"], dependencies=[Depends(require_god)])


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: AdminRole
    last_modified_at: datetime


@router.get("", response_model=list[AdminOut])
def list_admins(admins: AdminsRepository = Depends(get_admins_repository)):
    return admins.list_admins()


@router.put("/{admin_id}/role", response_model=AdminOut)
def update_role(
    admin_id: Identifier,
    payload: RoleChange,
    actor: Admin = Depends(require_god),
    admins: AdminsRepository = Depends(get_admins_repository),
):
    """A god can promote or demote another account, never their own."""
    with http_errors():
        if actor.id == admin_id:
            raise AdminConflict("cannot_change_own_role")
        target = admins.get_admin(admin_id)
        if not target:
            raise AdminResourceNotFound("admin_not_found")
        if target.last_modified_at != payload.last_modified_at:
            raise AdminConflict("admin_role_changed")
        if target.role == payload.role:
            return target
        try:
            return admins.change_role(actor, target, payload.role)
        except ConditionFailedError as exc:
            raise AdminConflict("admin_role_changed") from exc

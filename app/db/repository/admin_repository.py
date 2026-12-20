"""Repository layer for admin profile persistence in DynamoDB."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from boto3.dynamodb.conditions import Attr

from ..db import Database
from ..models import Admin
from ..models.admin import AdminRole
from .users_repository import UsersRepository


class AdminsRepository:
    """Repository for managing ``Admin`` records in DynamoDB.

    Uses the single-table item layout:
        - ``PK``: ``ADMIN#<admin_id>``
        - ``SK``: ``PROFILE``
        - ``GSI6PK``: ``FIREBASE#<firebase_uid>`` (sparse; set when ``firebase_uid`` is present)
        - ``GSI6SK``: ``PROFILE``

    Attributes:
        db: Shared ``Database`` wrapper instance provided via dependency injection.
    """

    PK_PREFIX = "ADMIN#"
    PROFILE_SK = "PROFILE"
    GSI6_NAME = "GSI6"
    GSI6_PK = "GSI6PK"
    GSI6_SK = "GSI6SK"
    FIREBASE_PREFIX = "FIREBASE#"

    def __init__(self, db: Database) -> None:
        """Initialize the repository with a ``Database`` dependency.

        Args:
            db: Shared DynamoDB ``Database`` instance.
        """
        self.db = db

    def _pk(self, admin_id: str) -> str:
        """Build the DynamoDB partition key for an admin ID."""
        return f"{self.PK_PREFIX}{admin_id}"

    @staticmethod
    def _logout_key(uid: str, auth_time: int) -> tuple[str, str]:
        """Scope sign-out to one Firebase identity and sign-in time."""
        return f"ADMIN_SESSION#{uid}", f"LOGOUT#{auth_time}"

    def sign_out(self, uid: str, auth_time: int) -> None:
        """Keep the marker across token refreshes without storing credentials."""
        pk, sk = self._logout_key(uid, auth_time)
        self.db.put_item({self.db.PK: pk, self.db.SK: sk})

    def is_signed_out(self, uid: str, auth_time: int) -> bool:
        """Read the marker consistently so logout takes effect immediately."""
        pk, sk = self._logout_key(uid, auth_time)
        return bool(self.db.query(pk, sk_eq=sk, consistent_read=True))

    def profile_counts(self) -> dict[str, int]:
        """Count all student and admin profiles, including preloaded accounts.

        The UID indexes omit unlinked accounts. Read only profile keys in one
        scan so applications and other records never inflate the totals.
        """
        profiles = self.db.scan(
            filter_condition=Attr(self.db.SK).eq(self.PROFILE_SK),
            projection=(self.db.PK,),
        )
        totals = {"students": 0, "admins": 0}
        for profile in profiles:
            key = profile[self.db.PK]
            if key.startswith(UsersRepository.PK_PREFIX):
                totals["students"] += 1
            elif key.startswith(self.PK_PREFIX):
                totals["admins"] += 1
        return totals

    @classmethod
    def _gsi6_pk(cls, firebase_uid: str) -> str:
        """Build the GSI6 partition key for a Firebase UID."""
        clean_uid = firebase_uid.strip()
        if not clean_uid:
            raise ValueError("firebase_uid cannot be empty")
        return f"{cls.FIREBASE_PREFIX}{clean_uid}"

    def _to_item(self, admin: Admin) -> dict[str, Any]:
        """Convert an ``Admin`` model into a DynamoDB item dictionary."""
        item: dict[str, Any] = {
            self.db.PK: self._pk(admin.id),
            self.db.SK: self.PROFILE_SK,
            "name": admin.name,
            "email": str(admin.email),
            "role": admin.role,
            "firebase_uid": admin.firebase_uid,
            "created_at": admin.created_at,
            "last_modified_at": admin.last_modified_at,
        }
        # Sparse GSI6: omit string index keys when firebase_uid is None/empty so DynamoDB accepts preloaded admins.
        if admin.firebase_uid:
            item[self.GSI6_PK] = self._gsi6_pk(admin.firebase_uid)
            item[self.GSI6_SK] = self.PROFILE_SK
        return item

    def _from_item(self, item: dict[str, Any]) -> Admin:
        """Convert a raw DynamoDB item dictionary into a validated ``Admin`` model.

        Args:
            item: Raw dictionary returned by ``Database`` operations.

        Returns:
            Admin: Validated ``Admin`` instance.

        Raises:
            ValueError: If the item's ``PK`` does not match ``ADMIN#<id>`` or
                attribute validation fails.
        """
        pk = item[self.db.PK]
        if not isinstance(pk, str) or not pk.startswith(self.PK_PREFIX):
            raise ValueError(f"Invalid admin PK format: {pk!r}")

        return Admin(
            id=pk.removeprefix(self.PK_PREFIX),
            name=item["name"],
            email=item["email"],
            role="god" if item.get("role") == "god" else "admin",
            firebase_uid=item.get("firebase_uid"),
            created_at=item["created_at"],
            last_modified_at=item["last_modified_at"],
        )

    def create_admin(self, admin: Admin) -> Admin:
        """Persist a new admin profile without overwriting an existing admin.

        The caller is responsible for assigning ``admin.id`` prior to calling
        this method.

        Args:
            admin: Validated ``Admin`` model to insert.

        Returns:
            Admin: The persisted ``Admin`` model.

        Raises:
            ConditionFailedError: If a profile with the same ``admin.id`` already exists.
            DatabaseError: If the DynamoDB ``PutItem`` operation fails.
        """
        now = datetime.now(timezone.utc)
        admin.created_at = now
        admin.last_modified_at = now

        self.db.put_item(self._to_item(admin), overwrite=False)
        return admin

    def get_admin(self, admin_id: str) -> Admin | None:
        """Retrieve an admin profile by admin ID (Access Pattern AAP1).

        Args:
            admin_id: Unique admin identifier (without the ``ADMIN#`` prefix).

        Returns:
            Admin | None: The matching ``Admin`` model, or ``None`` if not found.

        Raises:
            DatabaseError: If the DynamoDB ``GetItem`` operation fails.
            ValueError: If the stored item has an invalid format.
        """
        # Resolve current privileges on every request, even for a linked Firebase UID.
        item = self.db.get_item(self._pk(admin_id), self.PROFILE_SK, consistent_read=True)
        return self._from_item(item) if item is not None else None

    def list_admins(self) -> list[Admin]:
        rows = self.db.scan(
            filter_condition=Attr(self.db.PK).begins_with(self.PK_PREFIX)
            & Attr(self.db.SK).eq(self.PROFILE_SK),
            consistent_read=True,
        )
        return sorted(map(self._from_item, rows), key=lambda admin: (admin.name.casefold(), admin.id))

    def change_role(self, actor: Admin, target: Admin, role: AdminRole) -> Admin:
        """Recheck the acting god and target revision together to prevent mutual demotions."""
        now = datetime.now(timezone.utc)
        self.db.transact_write([
            {"ConditionCheck": {
                "Key": {"PK": self._pk(actor.id), "SK": self.PROFILE_SK},
                "ConditionExpression": "#role = :god",
                "ExpressionAttributeNames": {"#role": "role"},
                "ExpressionAttributeValues": {":god": "god"},
            }},
            {"Update": {
                "Key": {"PK": self._pk(target.id), "SK": self.PROFILE_SK},
                "ConditionExpression": "last_modified_at = :revision",
                "UpdateExpression": "SET #role = :new, last_modified_at = :now, role_changed_by = :actor",
                "ExpressionAttributeNames": {"#role": "role"},
                "ExpressionAttributeValues": {
                    ":revision": target.last_modified_at, ":new": role, ":now": now, ":actor": actor.id,
                },
            }},
        ])
        return target.model_copy(update={"role": role, "last_modified_at": now})

    def get_admin_by_firebase_uid(self, firebase_uid: str) -> Admin | None:
        """Retrieve an admin profile by its Firebase authentication UID via ``GSI6``.

        Args:
            firebase_uid: Firebase UID associated with the admin.

        Returns:
            Admin | None: The matching ``Admin`` model, or ``None`` if not found.

        Raises:
            ValueError: If ``firebase_uid`` is empty or the stored item has an invalid format.
            DatabaseError: If the DynamoDB ``Query`` operation fails.
        """
        items = self.db.query(
            self._gsi6_pk(firebase_uid),
            sk_eq=self.PROFILE_SK,
            limit=1,
            index_name=self.GSI6_NAME,
        )
        return self._from_item(items[0]) if items else None

    def update_admin(self, admin_id: str, updates: dict[str, Any]) -> Admin:
        """Update fields on an existing pre-loaded admin profile."""
        updates["last_modified_at"] = datetime.now(timezone.utc)
        self.db.update_item(
            self._pk(admin_id),
            self.PROFILE_SK,
            updates,
            must_exist=True,
        )
        return self.get_admin(admin_id)

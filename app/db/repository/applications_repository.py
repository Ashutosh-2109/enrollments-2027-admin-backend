"""Repository layer for application persistence in DynamoDB."""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

from boto3.dynamodb.conditions import Attr, ConditionBase

from ..db import Database
from ..models import Application, ApplicationStatus


class ApplicationsRepository:
    """Repository for managing ``Application`` records in DynamoDB.

    Uses the single-table item layout:
        - ``PK``: ``USER#<user_id>``
        - ``SK``: ``CYCLE#<cycle>#APPL#<application_id>``
        - ``domain``: ``DOMAIN#<domain_code>``
        - ``subdomain``: ``SUBDOMAIN#<subdomain_code>``
        - ``status``: ``accepted`` | ``rejected`` | ``in_progress``

    Attributes:
        db: Shared ``Database`` wrapper instance provided via dependency injection.

    Notes:
        This repository handles persistence and key/model conversion only.
        Business policies—such as locking domain and subdomain edits after
        the selection period ends—must be enforced by the service layer.
    """

    USER_PK_PREFIX = "USER#"
    CYCLE_SK_PREFIX = "CYCLE#"
    APPL_SK_SEGMENT = "#APPL#"
    DOMAIN_PREFIX = "DOMAIN#"
    SUBDOMAIN_PREFIX = "SUBDOMAIN#"

    def __init__(self, db: Database) -> None:
        """Initialize the repository with a ``Database`` dependency.

        Args:
            db: Shared DynamoDB ``Database`` instance.
        """
        self.db = db

    def _pk(self, user_id: str) -> str:
        """Build the DynamoDB partition key for a user's applications."""
        return f"{self.USER_PK_PREFIX}{user_id}"

    def _sk(self, cycle: int, application_id: str) -> str:
        """Build the DynamoDB sort key for an application."""
        return f"{self.CYCLE_SK_PREFIX}{cycle}{self.APPL_SK_SEGMENT}{application_id}"

    def _cycle_prefix(self, cycle: int | None = None) -> str:
        """Build a sort-key prefix for querying all cycles or one specific cycle."""
        if cycle is None:
            return self.CYCLE_SK_PREFIX
        return f"{self.CYCLE_SK_PREFIX}{cycle}{self.APPL_SK_SEGMENT}"

    def _to_item(self, application: Application) -> dict[str, Any]:
        """Convert an ``Application`` model into a DynamoDB item dictionary."""
        return {
            self.db.PK: self._pk(application.user_id),
            self.db.SK: self._sk(application.cycle, application.id),
            "domain": f"{self.DOMAIN_PREFIX}{application.domain_code}",
            "subdomain": f"{self.SUBDOMAIN_PREFIX}{application.subdomain_code}",
            "status": application.status.value,
            "created_at": application.created_at,
            "last_modified_at": application.last_modified_at,
        }

    def _from_item(self, item: dict[str, Any]) -> Application:
        """Convert a raw DynamoDB item dictionary into an ``Application`` model.

        Args:
            item: Raw dictionary returned by ``Database`` operations.

        Returns:
            Application: Validated ``Application`` instance.

        Raises:
            ValueError: If keys or prefixed attributes do not match the expected schema.
        """
        pk = item[self.db.PK]
        sk = item[self.db.SK]
        if not isinstance(pk, str) or not pk.startswith(self.USER_PK_PREFIX):
            raise ValueError(f"Invalid application PK format: {pk!r}")
        if (
            not isinstance(sk, str)
            or not sk.startswith(self.CYCLE_SK_PREFIX)
            or self.APPL_SK_SEGMENT not in sk
        ):
            raise ValueError(f"Invalid application SK format: {sk!r}")

        cycle_str, app_id = sk.removeprefix(self.CYCLE_SK_PREFIX).split(
            self.APPL_SK_SEGMENT, 1
        )
        domain_raw = item["domain"]
        subdomain_raw = item["subdomain"]
        if not isinstance(domain_raw, str) or not domain_raw.startswith(
            self.DOMAIN_PREFIX
        ):
            raise ValueError(f"Invalid application domain format: {domain_raw!r}")
        if not isinstance(subdomain_raw, str) or not subdomain_raw.startswith(
            self.SUBDOMAIN_PREFIX
        ):
            raise ValueError(f"Invalid application subdomain format: {subdomain_raw!r}")

        return Application(
            id=app_id,
            user_id=pk.removeprefix(self.USER_PK_PREFIX),
            cycle=int(cycle_str),
            domain_code=domain_raw.removeprefix(self.DOMAIN_PREFIX),
            subdomain_code=subdomain_raw.removeprefix(self.SUBDOMAIN_PREFIX),
            status=ApplicationStatus(item["status"]),
            created_at=item["created_at"],
            last_modified_at=item["last_modified_at"],
        )

    def _ensure_unique_subdomain(
        self,
        user_id: str,
        cycle: int,
        subdomain_code: str,
        exclude_application_id: str | None = None,
    ) -> None:
        """Verify that a user has no other application for ``(cycle, subdomain_code)``.

        Raises:
            ValueError: If another application already exists for the same
                ``(user_id, cycle, subdomain_code)``.
        """
        # Use strongly consistent reads so rapid duplicate submissions cannot bypass the check.
        existing = self.db.query(
            pk=self._pk(user_id),
            sk_begins_with=self._cycle_prefix(cycle),
            filter_condition=Attr("subdomain").eq(
                f"{self.SUBDOMAIN_PREFIX}{subdomain_code}"
            ),
            consistent_read=True,
        )
        if exclude_application_id is not None:
            excluded_sk = self._sk(cycle, exclude_application_id)
            existing = [
                item for item in existing if item.get(self.db.SK) != excluded_sk
            ]

        if existing:
            raise ValueError(
                f"User {user_id!r} already has an application for subdomain "
                f"{subdomain_code!r} in cycle {cycle}"
            )

    def _update_fields(
        self,
        user_id: str,
        cycle: int,
        application_id: str,
        updates: dict[str, Any],
    ) -> Application:
        """Apply validated attribute updates to an existing application record."""
        updated = self.db.update_item(
            self._pk(user_id),
            self._sk(cycle, application_id),
            updates,
            must_exist=True,
        )
        return self._from_item(updated)

    def _scan_cycle_applications(
        self,
        cycle: int,
        extra_condition: ConditionBase | None = None,
    ) -> list[Application]:
        """Scan application items for a cycle with an optional extra filter."""
        # Both USER# prefix and CYCLE#<cycle>#APPL# are needed to isolate applications in single-table scans.
        condition: ConditionBase = Attr(self.db.PK).begins_with(
            self.USER_PK_PREFIX
        ) & Attr(self.db.SK).begins_with(self._cycle_prefix(cycle))
        if extra_condition is not None:
            condition &= extra_condition

        items = self.db.scan(filter_condition=condition)
        return [self._from_item(item) for item in items]

    def create_application(self, application: Application) -> Application:
        """Persist a new application while enforcing uniqueness per ``(user_id, cycle, subdomain)``.

        The caller is responsible for assigning ``application.id`` prior to
        calling this method.

        Args:
            application: Validated ``Application`` model to insert.

        Returns:
            Application: The persisted ``Application`` model.

        Raises:
            ValueError: If the user already has an application for the same
                ``(cycle, subdomain_code)``.
            ConditionFailedError: If an application with the same key already exists.
            DatabaseError: If DynamoDB operations fail.
        """
        self._ensure_unique_subdomain(
            application.user_id,
            application.cycle,
            application.subdomain_code,
        )
        self.db.put_item(self._to_item(application), overwrite=False)
        return application

    def get_application(
        self,
        user_id: str,
        cycle: int,
        application_id: str,
    ) -> Application | None:
        """Retrieve a single application by its composite primary key.

        Args:
            user_id: Identifier of the applicant (without ``USER#`` prefix).
            cycle: Enrollment cycle year (e.g., ``2026``).
            application_id: Unique application identifier (without ``APPL#`` prefix).

        Returns:
            Application | None: The matching ``Application`` model, or ``None``
            if not found.

        Raises:
            DatabaseError: If the DynamoDB ``GetItem`` operation fails.
            ValueError: If the stored item has an invalid format.
        """
        item = self.db.get_item(
            self._pk(user_id),
            self._sk(cycle, application_id),
        )
        return self._from_item(item) if item is not None else None

    def get_applications_from_user(
        self,
        user_id: str,
        cycle: int | None = None,
    ) -> list[Application]:
        """Retrieve all applications for a user, optionally filtered by cycle (Access Pattern UAP2).

        Args:
            user_id: Identifier of the user.
            cycle: Optional enrollment cycle year to narrow the query.

        Returns:
            list[Application]: List of matching applications (empty list if none).

        Raises:
            DatabaseError: If the DynamoDB ``Query`` operation fails.
            ValueError: If any stored item has an invalid format.
        """
        items = self.db.query(
            pk=self._pk(user_id),
            sk_begins_with=self._cycle_prefix(cycle),
        )
        return [self._from_item(item) for item in items]

    def get_applications_by_cycle(self, cycle: int) -> list[Application]:
        """Retrieve all applications in a given enrollment cycle (Access Pattern AAP2).

        Args:
            cycle: Enrollment cycle year.

        Returns:
            list[Application]: All applications found for the cycle.

        Raises:
            DatabaseError: If the DynamoDB ``Scan`` operation fails.
            ValueError: If any stored item has an invalid format.

        Notes:
            Temporarily uses a table scan until ``GSI1`` is configured.
        """
        # TODO: Replace scan with GSI1 query once GSIs are configured.
        return self._scan_cycle_applications(cycle)

    def get_applications_by_domain(
        self,
        cycle: int,
        domain_code: str | None = None,
        subdomain_code: str | None = None,
    ) -> list[Application]:
        """Retrieve applications in a cycle by domain and/or subdomain (Access Pattern AAP3).

        Args:
            cycle: Enrollment cycle year.
            domain_code: Optional parent domain code (e.g., ``"TECH"``).
            subdomain_code: Optional subdomain code (e.g., ``"CC"``).

        Returns:
            list[Application]: Matching applications in the cycle.

        Raises:
            ValueError: If neither ``domain_code`` nor ``subdomain_code`` is
                provided, or if a supplied code is empty.
            DatabaseError: If the DynamoDB ``Scan`` operation fails.

        Notes:
            Temporarily uses a table scan until ``GSI1`` is configured. Once
            ``GSI1`` (``GSI1PK=CYCLE#<cycle>``, ``GSI1SK=DOMAIN#...#SUBDOMAIN#...``)
            is active, querying by subdomain prefix will require ``domain_code``.
        """
        # TODO: Replace scan with GSI1 query once GSIs are configured.
        if domain_code is None and subdomain_code is None:
            raise ValueError(
                "At least one of domain_code or subdomain_code must be provided"
            )

        cond: ConditionBase | None = None
        if domain_code is not None:
            cleaned_domain = domain_code.strip()
            if not cleaned_domain:
                raise ValueError("domain_code cannot be empty")
            cond = Attr("domain").eq(f"{self.DOMAIN_PREFIX}{cleaned_domain}")

        if subdomain_code is not None:
            cleaned_subdomain = subdomain_code.strip()
            if not cleaned_subdomain:
                raise ValueError("subdomain_code cannot be empty")
            sub_cond = Attr("subdomain").eq(
                f"{self.SUBDOMAIN_PREFIX}{cleaned_subdomain}"
            )
            cond = sub_cond if cond is None else (cond & sub_cond)

        return self._scan_cycle_applications(cycle, extra_condition=cond)

    def get_applications_by_status(
        self,
        cycle: int,
        status: ApplicationStatus,
    ) -> list[Application]:
        """Retrieve applications in a cycle filtered by status (Access Pattern AAP4).

        Args:
            cycle: Enrollment cycle year.
            status: Target ``ApplicationStatus`` value.

        Returns:
            list[Application]: Matching applications in the cycle.

        Raises:
            ValueError: If ``status`` is not a valid ``ApplicationStatus`` or
                any stored item has an invalid format.
            DatabaseError: If the DynamoDB ``Scan`` operation fails.

        Notes:
            Temporarily uses a table scan until ``GSI2`` is configured.
        """
        # TODO: Replace scan with GSI2 query once GSIs are configured.
        status_val = ApplicationStatus(status).value
        return self._scan_cycle_applications(
            cycle,
            extra_condition=Attr("status").eq(status_val),
        )

    def update_application_selection(
        self,
        user_id: str,
        cycle: int,
        application_id: str,
        domain_code: str | None = None,
        subdomain_code: str | None = None,
    ) -> Application:
        """Update the domain and/or subdomain selection on an existing application.

        Args:
            user_id: Identifier of the applicant.
            cycle: Enrollment cycle year.
            application_id: Identifier of the application to update.
            domain_code: Optional new domain code.
            subdomain_code: Optional new subdomain code.

        Returns:
            Application: Updated ``Application`` model.

        Raises:
            ValueError: If neither field is provided, validation fails, or the
                user already has another application for the target
                ``(cycle, subdomain_code)``.
            ConditionFailedError: If the application does not exist.
            DatabaseError: If DynamoDB operations fail.

        Notes:
            Domain and subdomain selections are only editable during the
            designated selection period. The service layer must enforce the
            selection-period lock before calling this method.
        """
        if domain_code is None and subdomain_code is None:
            raise ValueError(
                "At least one of domain_code or subdomain_code must be provided"
            )

        probe = Application(
            id=application_id,
            user_id=user_id,
            cycle=cycle,
            domain_code=domain_code if domain_code is not None else "TECH",
            subdomain_code=subdomain_code if subdomain_code is not None else "CC",
            created_at=datetime.now(timezone.utc),
            last_modified_at=datetime.now(timezone.utc),
        )
        if domain_code is not None and not probe.domain_code:
            raise ValueError("domain_code cannot be empty")
        if subdomain_code is not None and not probe.subdomain_code:
            raise ValueError("subdomain_code cannot be empty")

        if subdomain_code is not None:
            self._ensure_unique_subdomain(
                user_id,
                cycle,
                probe.subdomain_code,
                exclude_application_id=application_id,
            )

        updates: dict[str, Any] = {}
        updates["last_modified_at"] = datetime.now(timezone.utc)
        if domain_code is not None:
            updates["domain"] = f"{self.DOMAIN_PREFIX}{probe.domain_code}"
        if subdomain_code is not None:
            updates["subdomain"] = f"{self.SUBDOMAIN_PREFIX}{probe.subdomain_code}"

        return self._update_fields(user_id, cycle, application_id, updates)

    def update_application_status(
        self,
        user_id: str,
        cycle: int,
        application_id: str,
        status: ApplicationStatus,
    ) -> Application:
        """Update only the status of an existing application.

        Kept separate from ``update_application_selection()`` so status
        transitions (e.g., accepting or rejecting applicants) remain
        independent of the selection-period lock.

        Args:
            user_id: Identifier of the applicant.
            cycle: Enrollment cycle year.
            application_id: Identifier of the application to update.
            status: New ``ApplicationStatus`` value.

        Returns:
            Application: Updated ``Application`` model.

        Raises:
            ValueError: If ``status`` is not a valid ``ApplicationStatus``.
            ConditionFailedError: If the application does not exist.
            DatabaseError: If the DynamoDB ``UpdateItem`` operation fails.
        """
        status_val = ApplicationStatus(status).value
        return self._update_fields(
            user_id,
            cycle,
            application_id,
            {"status": status_val, "last_modified_at": datetime.now(timezone.utc)},
        )

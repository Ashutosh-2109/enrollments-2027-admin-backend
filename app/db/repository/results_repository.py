"""Persistence for per-application round results."""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any

from boto3.dynamodb.conditions import Attr

from ..db import Database
from ..models import RoundResult


class ResultsRepository:
    """Repository for managing ``RoundResult`` records in DynamoDB.

    Uses the single-table item layout:
        - ``PK``: ``CYCLE#<cycle>#ROUND#<number:02d>``
        - ``SK``: ``RESULT#<application_id>``

    Attributes:
        db: Shared ``Database`` wrapper provided via dependency injection.

    Notes:
        User lookups use application keys under ``USER#<user_id>`` with sort keys
        ``CYCLE#<cycle>#APPL#<application_id>``. Application result lookups rely
        on configured round records. Authorization and scoring belong to the
        service layer. Writes preserve caller-supplied timestamps.
    """

    def __init__(self, db: Database) -> None:
        """Initialize the repository with a shared Database dependency.

        Args:
            db: Shared DynamoDB ``Database`` instance.
        """
        self.db = db

    @staticmethod
    def _pk(cycle: int, round_number: int) -> str:
        """Build the DynamoDB partition key.

        Args:
            cycle: Enrollment cycle year.
            round_number: Round number, starting at 1.

        Returns:
            str: Formatted DynamoDB key.

        Raises:
            ValueError: If round_number is less than 1.
        """
        if round_number < 1:
            raise ValueError("round number must be at least 1")
        return f"CYCLE#{cycle}#ROUND#{round_number:02d}"

    @staticmethod
    def _sk(application_id: str) -> str:
        """Build the DynamoDB sort key.

        Args:
            application_id: Application identifier without a key prefix.

        Returns:
            str: Formatted DynamoDB key.

        Raises:
            ValueError: If application_id is empty.
        """
        if not application_id:
            raise ValueError("application_id cannot be empty")
        return f"RESULT#{application_id}"

    def _to_item(self, result: RoundResult) -> dict[str, Any]:
        """Convert a validated model into an item dictionary.

        Args:
            result: Validated result model, including caller-supplied timestamps.

        Returns:
            dict[str, Any]: Item attributes; Database performs DynamoDB value serialization.
        """
        return {
            self.db.PK: self._pk(result.cycle, result.round_number),
            self.db.SK: self._sk(result.application_id),
            "score": result.score,
            "status": result.status.value,
            "created_at": result.created_at,
            "last_modified_at": result.last_modified_at,
        }

    def _from_item(self, item: dict[str, Any]) -> RoundResult:
        """Convert a stored item into a validated model.

        Args:
            item: Raw item dictionary returned by the Database wrapper.

        Returns:
            RoundResult: Validated model with its stored or supplied timestamps.

        Raises:
            ValueError: If key parsing or model validation fails.
            KeyError: If a stored item is missing a required attribute.
        """
        item = self.db.from_dynamo(item)
        pk, sk = item[self.db.PK], item[self.db.SK]
        if not isinstance(pk, str) or not pk.startswith("CYCLE#") or "#ROUND#" not in pk:
            raise ValueError(f"Invalid result PK: {pk!r}")
        if not isinstance(sk, str) or not sk.startswith("RESULT#"):
            raise ValueError(f"Invalid result SK: {sk!r}")
        cycle, number = pk.removeprefix("CYCLE#").split("#ROUND#", 1)
        return RoundResult(
            cycle=int(cycle),
            round_number=int(number),
            application_id=sk.removeprefix("RESULT#"),
            score=item["score"],
            status=item["status"],
            created_at=item["created_at"],
            last_modified_at=item["last_modified_at"],
        )

    def create_result(self, result: RoundResult) -> RoundResult:
        """Persist a new result without overwriting an existing result.

        Args:
            result: Validated result model, including caller-supplied timestamps.

        Returns:
            RoundResult: Validated model with its stored or supplied timestamps.

        Raises:
            ConditionFailedError: If the record already exists.
            DatabaseError: If a DynamoDB operation fails.
        """
        result.created_at = datetime.now(timezone.utc) 
        result.last_modified_at = datetime.now(timezone.utc)

        self.db.put_item(self._to_item(result), overwrite=False)
        return result

    def get_result(
        self, cycle: int, round_number: int, application_id: str
    ) -> RoundResult | None:
        """Retrieve one application result for a cycle and round.

        Args:
            cycle: Enrollment cycle year.
            round_number: Round number, starting at 1.
            application_id: Application identifier without a key prefix.

        Returns:
            RoundResult | None: Matching model, or None when no record exists.

        Raises:
            DatabaseError: If a DynamoDB operation fails.
            ValueError: If key parsing or model validation fails.
            KeyError: If a stored item is missing a required attribute.
        """
        item = self.db.get_item(self._pk(cycle, round_number), self._sk(application_id))
        return self._from_item(item) if item is not None else None

    def get_results_for_round(self, cycle: int, round_number: int) -> list[RoundResult]:
        """Retrieve the round leaderboard, highest score first (AAP7).

        Args:
            cycle: Enrollment cycle year.
            round_number: Round number, starting at 1.

        Returns:
            list[RoundResult]: Matching models, or an empty list when none exist.

        Raises:
            DatabaseError: If a DynamoDB operation fails.
            ValueError: If key parsing or model validation fails.
            KeyError: If a stored item is missing a required attribute.

        Notes:
            All matching results are loaded and sorted in memory. Equal scores
            are ordered by application ID for deterministic output.
        """
        items = self.db.query(
            self._pk(cycle, round_number), sk_begins_with="RESULT#"
        )
        return sorted(
            (self._from_item(item) for item in items),
            key=lambda result: (-result.score, result.application_id),
        )

    def get_results_from_user(
        self, user_id: str, cycle: int | None = None
    ) -> list[RoundResult]:
        """Retrieve results across a user's applications (UAP5).

        Args:
            user_id: User identifier without the ``USER#`` prefix.
            cycle: Enrollment cycle year. None includes all cycles.

        Returns:
            list[RoundResult]: Matching models, or an empty list when none exist.

        Raises:
            DatabaseError: If a DynamoDB operation fails.
            ValueError: If key parsing or model validation fails.
            KeyError: If a stored item is missing a required attribute.
            ValueError: If user_id is empty or whitespace.

        Notes:
            Uses the ApplicationsRepository key layout directly. Results are
            ordered by cycle, application ID, and round number. The caller must
            supply the authenticated user ID or enforce admin access.
        """
        if not user_id or not user_id.strip():
            raise ValueError("user_id cannot be empty")
        prefix = "CYCLE#" if cycle is None else f"CYCLE#{cycle}#APPL#"
        applications = self.db.query(f"USER#{user_id}", sk_begins_with=prefix)
        results: list[RoundResult] = []
        for item in applications:
            sk = item[self.db.SK]
            if not isinstance(sk, str) or not sk.startswith("CYCLE#") or "#APPL#" not in sk:
                raise ValueError(f"Invalid application SK: {sk!r}")
            cycle_str, application_id = sk.removeprefix("CYCLE#").split("#APPL#", 1)
            results.extend(self.get_results_for_application(int(cycle_str), application_id))
        return sorted(
            results, key=lambda result: (result.cycle, result.application_id, result.round_number)
        )

    def get_results_for_application(
        self, cycle: int, application_id: str
    ) -> list[RoundResult]:
        """Retrieve application results across configured rounds in a cycle.

        Args:
            cycle: Enrollment cycle year.
            application_id: Application identifier without a key prefix.

        Returns:
            list[RoundResult]: Matching models, or an empty list when none exist.

        Raises:
            DatabaseError: If a DynamoDB operation fails.
            ValueError: If key parsing or model validation fails.
            KeyError: If a stored item is missing a required attribute.

        Notes:
            Queries configured round records, then reads one result per round.
            Rounds without a result are omitted; unconfigured rounds are not read.
        """
        rounds = self.db.query(f"CYCLE#{cycle}", sk_begins_with="ROUND#")
        results: list[RoundResult] = []
        for round_item in rounds:
            round_sk = round_item[self.db.SK]
            if not isinstance(round_sk, str) or not round_sk.startswith("ROUND#"):
                raise ValueError(f"Invalid round SK: {round_sk!r}")
            result = self.get_result(cycle, int(round_sk.removeprefix("ROUND#")), application_id)
            if result is not None:
                results.append(result)
        return results

    def update_result(self, result: RoundResult) -> RoundResult:
        """Replace an existing result without creating a missing record.

        Args:
            result: Validated result model, including caller-supplied timestamps.

        Returns:
            RoundResult: Validated model with its stored or supplied timestamps.

        Raises:
            ConditionFailedError: If the record does not exist.
            DatabaseError: If a DynamoDB operation fails.
        """
        result.last_modified_at = datetime.now(timezone.utc)

        self.db.put_item(
            self._to_item(result), condition=Attr(self.db.PK).exists()
        )
        return result

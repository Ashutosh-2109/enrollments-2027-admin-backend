"""Repository layer for response persistence in DynamoDB."""

from __future__ import annotations

from ..db import Database
from ..models import Response


class ResponsesRepository:
    """Reads and writes responses.

    PK: CYCLE#<cycle>#ROUND#<nn>#APPL#<application_id>
    SK: RESPONSE#<question_id>
    """

    def __init__(self, db: Database) -> None:
        self.db = db

    @staticmethod
    def _pk(cycle: int, round_number: int, application_id: str) -> str:
        return f"CYCLE#{cycle}#ROUND#{round_number:02d}#APPL#{application_id}"

    @staticmethod
    def _sk(question_id: str) -> str:
        return f"RESPONSE#{question_id}"

    def _from_item(
        self, item: dict, cycle: int, round_number: int, application_id: str
    ) -> Response:
        return Response(
            id=item[self.db.SK].removeprefix("RESPONSE#"),
            cycle=cycle,
            round_number=round_number,
            application_id=application_id,
            response=item["response"],
        )

    def get_response(
        self, cycle: int, round_number: int, application_id: str, question_id: str
    ) -> Response | None:
        """Retrieve one response, or None if not found."""
        item = self.db.get_item(
            self._pk(cycle, round_number, application_id), self._sk(question_id)
        )
        if item is None:
            return None
        return self._from_item(item, cycle, round_number, application_id)

    def get_responses_from_application(
        self, cycle: int, round_number: int, application_id: str
    ) -> list[Response]:
        """Retrieve all responses of an application for a round (AAP6)."""
        items = self.db.query(
            self._pk(cycle, round_number, application_id),
            sk_begins_with="RESPONSE#",
        )
        return [
            self._from_item(item, cycle, round_number, application_id)
            for item in items
        ]

    def save_response(self, response: Response) -> Response:
        """Creates the response, or replaces the earlier answer to that question."""
        self.db.put_item(
            {
                self.db.PK: self._pk(
                    response.cycle, response.round_number, response.application_id
                ),
                self.db.SK: self._sk(response.id),
                "response": response.response,
            }
        )
        return response
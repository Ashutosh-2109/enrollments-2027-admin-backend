import os
from typing import Optional, Iterable, Any
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Attr, ConditionBase, Key
from botocore.exceptions import ClientError


class DatabaseError(Exception):
    """Any unexpected error form DynamoDB's side"""


class ConditionFailedError(Exception):
    """If a conditional write was rejected"""


class Database:
    def __init__(self) -> None:
        self.PK = "PK"
        self.SK = "SK"
        self.table_name = os.getenv("DYNAMODB_TABLE_NAME")
        self.resource = boto3.resource(
            "dynamodb",
            region_name=os.getenv("AWS_REGION"),
            endpoint_url=os.getenv("DYNAMODB_ENDPOINT_URL"),
        )
        self.table = self.resource.Table(self.table_name)

    def get_item(self, pk: str, sk: str) -> Optional[dict]:
        try:
            resp = self.table.get_item(Key={self.PK: pk, self.SK: sk})
        except ClientError as e:
            raise DatabaseError(str(e)) from e

        item = resp.get("Item")
        return self.from_dynamo(item) if item else None

    def query_page(
        self,
        pk: str,
        sk_eq: Optional[str] = None,
        sk_begins_with: Optional[str] = None,
        sk_between: Optional[tuple[str, str]] = None,
        filter_condition: Optional[ConditionBase] = None,
        limit: Optional[int] = None,
        scan_forward: bool = True,
        consistent_read: bool = False,
        exclusive_start_key: Optional[dict] = None,
    ) -> tuple[list[dict], Optional[dict]]:
        if sum(x is not None for x in (sk_eq, sk_begins_with, sk_between)) > 1:
            raise ValueError("Use only one of sk_eq / sk_begins_with / sk_between")

        key_cond = Key(self.PK).eq(pk)

        if sk_eq is not None:
            key_cond &= Key(self.SK).eq(sk_eq)
        elif sk_begins_with is not None:
            key_cond &= Key(self.SK).begins_with(sk_begins_with)
        elif sk_between is not None:
            key_cond &= Key(self.SK).between(*sk_between)

        kwargs: dict[str, Any] = {
            "KeyConditionExpression": key_cond,
            "ScanIndexForward": scan_forward,
            "ConsistentRead": consistent_read,
        }

        if filter_condition is not None:
            kwargs["FilterExpression"] = filter_condition

        if limit is not None:
            kwargs["Limit"] = limit

        if exclusive_start_key:
            kwargs["ExclusiveStartKey"] = exclusive_start_key

        try:
            resp = self.table.query(**kwargs)
        except ClientError as e:
            raise DatabaseError(str(e)) from e

        return self.from_dynamo(resp.get("Items", [])), resp.get("LastEvaluatedKey")

    def query(
        self,
        pk: str,
        sk_eq: Optional[str] = None,
        sk_begins_with: Optional[str] = None,
        sk_between: Optional[tuple[str, str]] = None,
        filter_condition: Optional[ConditionBase] = None,
        limit: Optional[int] = None,
        scan_forward: bool = True,
        consistent_read: bool = False,
    ) -> list[dict]: 
        if limit is not None and limit < 0:
            raise ValueError("limit should be a positive number")

        if limit == 0:
            return[]

        items: list[dict] = []
        start_key: Optional[dict] = None

        while True:
            remaining = None if limit is None else limit - len(items)
            page, start_key = self.query_page(
                pk,
                sk_eq=sk_eq,
                sk_begins_with=sk_begins_with,
                sk_between=sk_between,
                filter_condition=filter_condition,
                limit=remaining,
                scan_forward=scan_forward,
                consistent_read=consistent_read,
                exclusive_start_key=start_key,
            )
            items.extend(page)

            if limit is not None and len(items) >= limit:
                return items[:limit]
            if not start_key:
                return items

    def scan(
        self,
        filter_condition: Optional[ConditionBase] = None,
        limit: Optional[int] = None,
    ) -> list[dict]:
        if limit is not None and limit < 0:
            raise ValueError("limit should be a positive number")

        if limit == 0:
            return[]

        items: list[dict] = []
        start_key: Optional[dict] = None

        while True:
            kwargs: dict[str, Any] = {}

            if filter_condition is not None:
                kwargs["FilterExpression"] = filter_condition

            if start_key:
                kwargs["ExclusiveStartKey"] = start_key

            try:
                resp = self.table.scan(**kwargs)
            except ClientError as e:
                raise DatabaseError(str(e)) from e

            items.extend(self.from_dynamo(resp.get("Items", [])))
            start_key = resp.get("LastEvaluatedKey")

            if limit is not None and len(items) >= limit:
                return items[:limit]
            if not start_key:
                return items

    def batch_get(self, keys: Iterable[tuple[str, str]]) -> list[dict]:
        keys = list(dict.fromkeys(keys))
        results: list[dict] = []

        for i in range(0, len(keys), 100):
            chunk = [{self.PK: pk, self.SK: sk} for pk, sk in keys[i : i + 100]]

            request = {self.table_name: {"Keys": chunk}}

            for _ in range(5):
                try:
                    resp = self.resource.batch_get_item(RequestItems=request)
                except ClientError as e:
                    raise DatabaseError(str(e)) from e

                results.extend(resp.get("Responses", {}).get(self.table_name, []))
                request = resp.get("UnprocessedKeys") or {}
                if not request:
                    break

        return self.from_dynamo(results)

    def put_item(
        self,
        item: dict,
        overwrite: bool = True,
        condition: Optional[ConditionBase] = None,
    ) -> None:
        if self.PK not in item or self.SK not in item:
            raise ValueError("Item must contain PK or SK")

        if not overwrite:
            not_exists = Attr(self.PK).not_exists() & Attr(self.SK).not_exists()
            condition = not_exists if condition is None else (not_exists & condition)

        kwargs: dict[str, Any] = {"Item": self.to_dynamo(item)}
        if condition is not None:
            kwargs["ConditionExpression"] = condition

        self.run_write(self.table.put_item, kwargs)

    def update_item(
        self,
        pk: str,
        sk: str,
        updates: dict[str, Any],
        must_exist: bool = True,
        condition: Optional[ConditionBase] = None,
    ) -> dict:
        if not updates:
            raise ValueError("updates should not be empty")

        if self.PK in updates or self.SK in updates:
            raise ValueError("Cannot update key attributes")

        names, values, parts = {}, {}, []

        for i, (field, val) in enumerate(updates.items()):
            names[f"#f{i}"] = field
            values[f":v{i}"] = self.to_dynamo(val)
            parts.append(f"#f{i} = :v{i}")

        kwargs: dict[str, Any] = {
            "Key": {self.PK: pk, self.SK: sk},
            "UpdateExpression": "SET " + ", ".join(parts),
            "ExpressionAttributeNames": names,
            "ExpressionAttributeValues": values,
            "ReturnValues": "ALL_NEW",
        }

        if must_exist:
            exists = Attr(self.PK).exists()
            condition = exists if condition is None else (exists & condition)

        if condition is not None:
            kwargs["ConditionExpression"] = condition

        resp = self.run_write(self.table.update_item, kwargs)
        return self.from_dynamo(resp.get("Attributes", {}))

    @staticmethod
    def to_dynamo(value: Any) -> Any:
        if isinstance(value, float):
            return Decimal(str(value))

        if isinstance(value, dict):
            return {k: Database.to_dynamo(v) for k, v in value.items()}

        if isinstance(value, (list, tuple)):
            return [Database.to_dynamo(v) for v in value]

        return value

    @staticmethod
    def from_dynamo(value: Any) -> Any:
        if isinstance(value, Decimal):
            return int(value) if value == value.to_integral_value() else float(value)

        if isinstance(value, dict):
            return {k: Database.from_dynamo(v) for k, v in value.items()}

        if isinstance(value, list):
            return [Database.from_dynamo(v) for v in value]

        if isinstance(value, set):
            return {Database.from_dynamo(v) for v in value}

        return value

    @staticmethod
    def run_write(fn, kwargs: dict) -> dict:
        try:
            return fn(**kwargs)
        except ClientError as e:
            code = e.response.get("Error", {}).get("Code")
            if code == "ConditionalCheckFailedException":
                raise ConditionFailedError("Condition check failed") from e
            raise DatabaseError(str(e)) from e

import os
from typing import Optional, Iterable, Any
import boto3
from boto3.dynamodb.conditions import Attr, ConditionBase, Key
from botocore.exceptions import ClientError

class Database:
    def __init__(self) -> None:
        self.PK = "PK"
        self.SK = "SK"
        self.table_name = os.getenv("DYNAMODB_TABLE_NAME")
        self.resource = boto3.resource(
            "dynamodb", 
            region_name = os.getenv("AWS_REGION"), 
            endpoint_url = os.getenv("DYNAMODB_ENDPOINT_URL")
        )
        self.table = self.resource.Table(self.table_name)

    def get_item(self, pk: str, sk: str) -> Optional[dict]:
        try:
            resp = self.table.get_item(
                Key = {self.PK: pk, self.SK: sk}
            )
        except ClientError as e:
            raise # Add error handling

        item = resp.get("Item")
        return item

    def batch_get(self, keys: Iterable[tuple[str, str]]) -> list[dict]:
        keys = list(dict.fromkeys(keys))
        results: list[dict] = []

        for i in range(0, len(keys), 100):
            chunk = [{self.PK: pk, self.SK: sk} for pk, sk in keys[i : i + 100]]

            request = {
                self.table_name: {"Keys": chunk}
            }

            for _ in range(5):
                try:
                    resp = self.resource.batch_get_item(RequestItems = request)
                except ClientError as e:
                    raise # Add error handling

                results.extend(resp.get("Responses", {}).get(self.table_name, []))
                request = resp.get("UnprocessedKeys") or {}
                if not request:
                    break

        return results

    def put_item(self, item: dict) -> None:
        if self.PK not in item or self.SK not in item:
            print("Error: PK or SK not in item")
            return

        kwargs: dict[str, Any] = {"Item": item}

        self.run_write(self.table.put_item, kwargs)

    def update_item(self, pk: str, sk: str, updates: dict[str, Any]) -> dict:
        if not updates:
            print("Error: updates should not be empty")
            return

        names, values, parts = {}, {}, []
        
        for i, (field, val) in enumerate(updates.items()):
            names[f"#f{i}"] = field
            values[f":v{i}"] = val
            parts.append(f"#f{i} = :v{i}")

        kwargs: dict[str, Any] = {
            "Key": {self.PK: pk, self.SK: sk},
            "UpdateExpression": "SET " + ", ".join(parts),
            "ExpressionAttributeNames": names,
            "ExpressionAttributeValues": values,
            "ReturnValues": "ALL_NEW",
        }

        resp = self.run_write(self.table.update_item, kwargs)
        return resp.get("Attributes", {})
    
    @staticmethod
    def run_write(fn, kwargs: dict) -> dict:
        try:
            return fn(**kwargs)
        except ClientError as e:
            raise # Again, add better error handling 
    

   

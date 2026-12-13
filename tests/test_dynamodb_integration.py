"""Exercise the repositories against an actual DynamoDB Local endpoint.

Run with DYNAMODB_TEST_ENDPOINT_URL=http://127.0.0.1:18000.
The test creates and deletes its own table.
"""

import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

import boto3

from app.db import ConditionFailedError, Database
from app.db.models import Domain, ResultStatus, Round, RoundResult, RoundStatus, Subdomain
from app.db.repository import DomainsRepository, ResultsRepository, RoundsRepository


class DynamoDBIntegrationTests(unittest.TestCase):
    def test_repositories_against_dynamodb_local(self):
        endpoint = os.getenv("DYNAMODB_TEST_ENDPOINT_URL")
        if not endpoint:
            self.skipTest("Set DYNAMODB_TEST_ENDPOINT_URL to run DynamoDB Local integration tests")
        if not endpoint.startswith(("http://127.0.0.1:", "http://localhost:")):
            self.fail("DYNAMODB_TEST_ENDPOINT_URL must point to localhost")

        table_name = f"enrollments-repositories-test-{uuid4().hex}"
        env = {
            "AWS_ACCESS_KEY_ID": "localtest",
            "AWS_SECRET_ACCESS_KEY": "localtest",
            "AWS_REGION": "us-east-1",
            "DYNAMODB_ENDPOINT_URL": endpoint,
            "DYNAMODB_TABLE_NAME": table_name,
        }
        with patch.dict(os.environ, env):
            resource = boto3.resource("dynamodb", region_name="us-east-1", endpoint_url=endpoint)
            table = resource.create_table(
                TableName=table_name,
                KeySchema=[
                    {"AttributeName": "PK", "KeyType": "HASH"},
                    {"AttributeName": "SK", "KeyType": "RANGE"},
                ],
                AttributeDefinitions=[
                    {"AttributeName": "PK", "AttributeType": "S"},
                    {"AttributeName": "SK", "AttributeType": "S"},
                ],
                BillingMode="PAY_PER_REQUEST",
            )
            try:
                table.wait_until_exists()
                db = Database()
                rounds = RoundsRepository(db)
                results = ResultsRepository(db)
                domains = DomainsRepository(db)
                now = datetime(2027, 1, 1, tzinfo=timezone.utc)

                round_ = Round(cycle=2027, number=1, status=RoundStatus.ACTIVE,
                               created_at=now, last_modified_at=now)
                rounds.create_round(round_)
                self.assertEqual(rounds.get_round(2027, 1), round_)
                self.assertEqual(rounds.get_rounds(2027), [round_])
                self.assertEqual(rounds.get_active_round(2027), round_)
                with self.assertRaises(ConditionFailedError):
                    rounds.create_round(round_)
                closed = round_.model_copy(update={"status": RoundStatus.CLOSED})
                rounds.update_round(closed)
                self.assertIsNone(rounds.get_active_round(2027))

                result = RoundResult(cycle=2027, round_number=1, application_id="app-1",
                                     score=3.5, status=ResultStatus.QUALIFIED,
                                     created_at=now, last_modified_at=now)
                results.create_result(result)
                self.assertEqual(results.get_result(2027, 1, "app-1"), result)
                self.assertEqual(results.get_results_for_round(2027, 1), [result])
                self.assertEqual(results.get_results_for_application(2027, "app-1"), [result])
                revised = result.model_copy(update={"score": 4.0})
                results.update_result(revised)
                self.assertEqual(results.get_result(2027, 1, "app-1"), revised)

                db.put_item({"PK": "USER#user-1", "SK": "CYCLE#2027#APPL#app-1"})
                db.put_item({"PK": "USER#user-2", "SK": "CYCLE#2027#APPL#app-2"})
                higher = result.model_copy(update={"application_id": "app-2", "score": 9.5})
                results.create_result(higher)
                self.assertEqual(results.get_results_for_round(2027, 1), [higher, revised])
                self.assertEqual(results.get_results_from_user("user-1"), [revised])
                self.assertEqual(results.get_results_from_user("user-1", 2027), [revised])
                self.assertEqual(results.get_results_from_user("user-1", 2028), [])
                self.assertEqual(results.get_results_from_user("missing"), [])

                domain = Domain(code="TECH", name="Technology", created_at=now,
                                last_modified_at=now)
                subdomain = Subdomain(domain_code="TECH", code="WEB", name="Web",
                                      created_at=now, last_modified_at=now)
                domains.create_domain(domain)
                domains.create_subdomain(subdomain)
                self.assertEqual(domains.get_domain("TECH"), domain)
                self.assertEqual(domains.get_domains(), [domain])
                self.assertEqual(domains.get_subdomain("TECH", "WEB"), subdomain)
                self.assertEqual(domains.get_subdomains("TECH"), [subdomain])
                self.assertEqual(domains.get_subdomains(), [subdomain])
                renamed = subdomain.model_copy(update={"name": "Web Development"})
                domains.update_subdomain(renamed)
                self.assertEqual(domains.get_subdomain("TECH", "WEB"), renamed)
            finally:
                table.delete()


if __name__ == "__main__":
    unittest.main()

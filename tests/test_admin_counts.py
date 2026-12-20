"""Dashboard totals for all student and admin profiles."""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from boto3.dynamodb.conditions import Attr
from fastapi.testclient import TestClient

from app.auth.dependencies import FirebaseClaims, get_token_claims
from app.db import Database, DatabaseError
from app.db.models import Admin
from app.db.repository import AdminsRepository
from app.dependencies import get_database
from app.main import create_app
from test_dynamodb_integration import local_database
from test_repositories import MemoryDatabase


class AdminCountsTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDatabase()
        now = datetime.now(timezone.utc)
        admin = Admin(
            id="staff", name="Staff", email="staff@vitstudent.ac.in",
            created_at=now, last_modified_at=now,
        )
        AdminsRepository(self.db).create_admin(admin)
        self.app = create_app()
        self.app.dependency_overrides[get_database] = lambda: self.db
        self.app.dependency_overrides[get_token_claims] = lambda: FirebaseClaims(
            uid=admin.id, email=admin.email, name=admin.name, picture=None,
            sign_in_provider="google.com",
            auth_time=1700000000,
        )
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def test_counts_include_preloaded_profiles_and_ignore_applications(self):
        self.assertEqual(self.client.get("/admin/counts").json(), {"students": 0, "admins": 1})
        for pk, sk in (
            ("USER#first", "PROFILE"),
            ("USER#first", "CYCLE#2027#APPL#one"),
            ("USER#first", "CYCLE#2026#APPL#two"),
            ("USER#second", "PROFILE"),
            ("ADMIN#other", "PROFILE"),
            ("ADMIN#other", "ACTIVITY"),
            ("TEAM#other", "PROFILE"),
        ):
            self.db.put_item({"PK": pk, "SK": sk})
        response = self.client.get("/admin/counts")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"students": 2, "admins": 2})

    def test_scan_projects_only_keys_and_follows_empty_pages(self):
        with patch("app.db.db.boto3.resource"):
            db = Database()
        first_key = {"PK": "USER#a", "SK": "PROFILE"}
        second_key = {"PK": "APP_FLAGS", "SK": "SELF"}
        db.table.scan.side_effect = [
            {"Items": [{"PK": "USER#a"}], "LastEvaluatedKey": first_key},
            {"Items": [], "LastEvaluatedKey": second_key},
            {"Items": [{"PK": "ADMIN#b"}]},
        ]
        self.assertEqual(AdminsRepository(db).profile_counts(), {"students": 1, "admins": 1})
        calls = db.table.scan.call_args_list
        self.assertEqual(len(calls), 3)
        for call, key in zip(calls, (None, first_key, second_key)):
            self.assertEqual(call.kwargs.get("ExclusiveStartKey"), key)
            self.assertEqual(call.kwargs["FilterExpression"], Attr("SK").eq("PROFILE"))
            self.assertEqual(call.kwargs["ProjectionExpression"], "#field0")
            self.assertEqual(call.kwargs["ExpressionAttributeNames"], {"#field0": "PK"})

    def test_database_failure_does_not_report_zero(self):
        with patch.object(self.db, "scan", side_effect=DatabaseError("offline")):
            response = self.client.get("/admin/counts")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "database_unavailable"})

    def test_counts_on_dynamodb_local(self):
        with local_database() as db:
            AdminsRepository(db).create_admin(AdminsRepository(self.db).get_admin("staff"))
            for key in ("USER#student", "TEAM#other"):
                db.put_item({"PK": key, "SK": "PROFILE"})
            db.put_item({"PK": "USER#student", "SK": "CYCLE#2027#APPL#test"})
            self.app.dependency_overrides[get_database] = lambda: db
            response = self.client.get("/admin/counts")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json(), {"students": 1, "admins": 1})

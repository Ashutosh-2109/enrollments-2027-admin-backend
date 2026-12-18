"""API tests for the admin round, question, and result endpoints."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from boto3.dynamodb.conditions import Attr, ConditionBase
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.admin_counts import router as counts_router
from app.api.admin_questions import router as questions_router
from app.api.admin_results import router as results_router
from app.api.admin_rounds import router as rounds_router
from app.api.admin_domains import router as domains_router
from app.auth.dependencies import FirebaseClaims, get_token_claims
from app.config import Settings, get_settings
from app.db import ConditionFailedError, Database, DatabaseError
from app.db.models import Admin, Application, Domain, Subdomain, User
from app.db.repository import (
    AdminsRepository,
    ApplicationsRepository,
    DomainsRepository,
    ResultsRepository,
    UsersRepository,
)
from app.dependencies import get_database
from test_repositories import MemoryDatabase

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)

MCQ = {
    "type": "mcq",
    "question": "What is a stack?",
    "options": {"a": "LIFO", "b": "FIFO"},
    "correct": "a",
}


def _holds(item: dict | None, condition: ConditionBase) -> bool:
    """Evaluate a write condition against a stored (serialized) item."""
    expr = condition.get_expression()
    values = expr["values"]
    if expr["operator"] == "AND":
        return all(_holds(item, child) for child in values)
    if expr["operator"] == "attribute_exists":
        return item is not None and values[0].name in item
    if expr["operator"] == "=":
        return item is not None and item.get(values[0].name) == values[1]
    raise NotImplementedError(expr["operator"])


class ConditionalDatabase(MemoryDatabase):
    """In-memory database that also evaluates update and delete conditions."""

    def _check(self, pk, sk, condition):
        if condition is not None and not _holds(self.items.get((pk, sk)), condition):
            raise ConditionFailedError("Condition check failed")

    def update_item(self, pk, sk, updates, must_exist=True, condition=None):
        self._check(pk, sk, condition)
        return super().update_item(pk, sk, updates, must_exist)

    def delete_item(self, pk, sk, condition=None):
        self._check(pk, sk, condition)
        self.items.pop((pk, sk), None)


class AdminEndpointsTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.db = ConditionalDatabase()
        self.uid = "admin1"
        app = FastAPI()
        for router in (counts_router, rounds_router, domains_router, questions_router, results_router):
            app.include_router(router)
        app.dependency_overrides[get_database] = lambda: self.db
        app.dependency_overrides[get_settings] = lambda: Settings(
            _env_file=None, current_cycle=2027
        )
        app.dependency_overrides[get_token_claims] = lambda: FirebaseClaims(
            uid=self.uid,
            email="admin@vitstudent.ac.in",
            name="Admin",
            picture=None,
            sign_in_provider="google.com",
        )
        self.app = app
        self.client = TestClient(app)
        self._seed()

    def _seed(self) -> None:
        stamps = {"created_at": NOW, "last_modified_at": NOW}
        AdminsRepository(self.db).create_admin(
            Admin(id="admin1", name="Admin", email="admin@vitstudent.ac.in", **stamps)
        )
        domains = DomainsRepository(self.db)
        domains.create_domain(Domain(code="TECH", name="Tech", **stamps))
        for code in ("CC", "WEB"):
            domains.create_subdomain(
                Subdomain(domain_code="TECH", code=code, name=code, **stamps)
            )
        users = UsersRepository(self.db)
        applications = ApplicationsRepository(self.db)
        applied = {"u1": ("CC", "WEB"), "u2": ("CC",), "u3": ("CC",)}
        for number, (user_id, codes) in enumerate(applied.items()):
            users.create_user(
                User(
                    id=user_id,
                    name=user_id,
                    reg_no=f"25BCE234{number}",
                    email=f"{user_id}@vitstudent.ac.in",
                    firebase_uid=user_id,
                    **stamps,
                )
            )
            for code in codes:
                applications.create_application(
                    Application(
                        id=f"{user_id}-{code}",
                        user_id=user_id,
                        cycle=2027,
                        domain_code="TECH",
                        subdomain_code=code,
                        **stamps,
                    )
                )

    def check(self, response, status, detail=None):
        self.assertEqual(response.status_code, status, response.text)
        if detail is not None:
            self.assertEqual(response.json()["detail"], detail)
        return response.json() if response.content else None

    def set_status(self, number, *statuses):
        for status in statuses:
            response = self.client.put(
                f"/admin/round/{number}", json={"status": status}
            )
            self.check(response, 200)

    def closed_round(self, number=1):
        self.check(self.client.post(f"/admin/round/{number}"), 201)
        self.set_status(number, "active", "closed")

    def post_score(self, application_id, score, number=1):
        return self.client.post(
            f"/admin/results/round/{number}/application/{application_id}",
            json={"user_id": application_id.split("-")[0], "score": score},
        )


class DatabaseUpdateTests(unittest.TestCase):
    def test_condition_values_do_not_overwrite_updated_values(self):
        env = {
            "AWS_ACCESS_KEY_ID": "test",
            "AWS_SECRET_ACCESS_KEY": "test",
            "AWS_REGION": "us-east-1",
            "DYNAMODB_TABLE_NAME": "test",
            "DYNAMODB_ENDPOINT_URL": "http://localhost:1",
        }
        with (
            patch.dict("os.environ", env),
            patch("botocore.endpoint.Endpoint.make_request") as send,
        ):
            send.return_value = (Mock(status_code=200), {})
            Database().update_item(
                "pk", "sk", {"status": "qualified"}, condition=Attr("score").eq(7)
            )
        body = json.loads(send.call_args.args[1]["body"])
        self.assertCountEqual(
            body["ExpressionAttributeValues"].values(), [{"S": "qualified"}, {"N": "7"}]
        )


class AdminAccessTests(AdminEndpointsTestCase):
    def test_every_route_rejects_non_admins(self):
        calls = [
            (method, path.replace("{id}", "1").replace("{round_id}", "1"))
            for path, operations in self.app.openapi()["paths"].items()
            for method in operations
        ]
        self.assertEqual(len(calls), 24)
        self.uid = "stranger"
        for method, path in calls:
            with self.subTest(method=method, path=path):
                response = self.client.request(method, path)
                self.check(response, 403, "not_listed")

        del self.app.dependency_overrides[get_token_claims]
        for method, path in calls:
            with self.subTest(method=method, path=path, token=None):
                response = self.client.request(method, path)
                self.check(response, 401, "missing_token")


class AdminCountsTests(AdminEndpointsTestCase):
    def test_counts_profiles_including_unlinked_accounts_but_excludes_applications(self):
        # The fixture has three students with four applications and one admin.
        self.db.put_item({"PK": "USER#preloaded", "SK": "PROFILE"})
        self.db.put_item({"PK": "ADMIN#other", "SK": "PROFILE"})
        self.db.put_item({"PK": "TEAM#other", "SK": "PROFILE"})
        self.db.put_item({"PK": "ADMIN#other", "SK": "ACTIVITY"})
        counts = self.check(self.client.get("/admin/counts"), 200)
        self.assertEqual(counts, {"students": 4, "admins": 2})

    def test_single_scan_projects_only_keys_and_follows_empty_pages(self):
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
            self.check(self.client.get("/admin/counts"), 503, "database_unavailable")


class AdminDomainTests(AdminEndpointsTestCase):
    def test_list_create_get_and_update_domains(self):
        listed = self.check(self.client.get("/admin/domains"), 200)
        self.assertEqual([domain["code"] for domain in listed], ["TECH"])
        self.assertEqual(
            [subdomain["code"] for subdomain in listed[0]["subdomains"]],
            ["CC", "WEB"],
        )

        created = self.check(
            self.client.post(
                "/admin/domain",
                json={"code": "DESIGN", "name": "Design", "desc": "Visual"},
            ),
            201,
        )
        self.assertEqual(created["code"], "DESIGN")
        self.assertTrue(created["created_at"])
        self.assertTrue(created["last_modified_at"])
        self.check(
            self.client.post(
                "/admin/domain", json={"code": "DESIGN", "name": "Duplicate"}
            ),
            409,
            "domain_already_exists",
        )

        fetched = self.check(self.client.get("/admin/domain/DESIGN"), 200)
        self.assertEqual(fetched["code"], "DESIGN")
        self.assertEqual(fetched["subdomains"], [])
        updated = self.check(
            self.client.put(
                "/admin/domain/DESIGN", json={"name": "Product Design", "desc": "UX"}
            ),
            200,
        )
        self.assertEqual(updated["name"], "Product Design")
        self.assertEqual(updated["created_at"], created["created_at"])
        self.assertNotEqual(updated["last_modified_at"], created["last_modified_at"])
        self.check(self.client.delete("/admin/domain/DESIGN"), 204)
        self.check(self.client.get("/admin/domain/DESIGN"), 404, "domain_not_found")

    def test_subdomain_crud_and_domain_delete_requires_no_children(self):
        created = self.check(
            self.client.post(
                "/admin/domain/TECH/subdomain/AI", json={"name": "AI", "desc": "ML"}
            ),
            201,
        )
        self.assertEqual(
            (created["domain_code"], created["code"]), ("TECH", "AI")
        )
        self.check(
            self.client.post(
                "/admin/domain/TECH/subdomain/AI", json={"name": "Duplicate"}
            ),
            409,
            "subdomain_already_exists",
        )
        self.check(self.client.delete("/admin/domain/TECH"), 409, "domain_has_subdomains")
        self.assertEqual(
            self.check(self.client.get("/admin/domain/TECH"), 200)["subdomains"][-1]["code"],
            "WEB",
        )
        self.assertEqual(
            self.check(self.client.get("/admin/domain/TECH/subdomain/AI"), 200), created
        )

        updated = self.check(
            self.client.put(
                "/admin/domain/TECH/subdomain/AI",
                json={"name": "Artificial Intelligence", "desc": "Updated"},
            ),
            200,
        )
        self.assertEqual(updated["name"], "Artificial Intelligence")
        self.assertEqual(updated["created_at"], created["created_at"])

        self.check(self.client.delete("/admin/domain/TECH/subdomain/AI"), 204)
        self.check(self.client.get("/admin/domain/TECH/subdomain/AI"), 404, "subdomain_not_found")
        self.check(
            self.client.post(
                "/admin/domain/DESIGN/subdomain/UX", json={"name": "User Experience"}
            ),
            404,
            "domain_not_found",
        )

    def test_domain_and_subdomain_not_found_and_payload_validation(self):
        self.check(self.client.get("/admin/domain/MISSING"), 404, "domain_not_found")
        self.check(
            self.client.put("/admin/domain/MISSING", json={"name": "Missing"}),
            404,
            "domain_not_found",
        )
        self.check(self.client.delete("/admin/domain/MISSING"), 404, "domain_not_found")
        self.check(
            self.client.get("/admin/domain/TECH/subdomain/MISSING"),
            404,
            "subdomain_not_found",
        )
        self.check(
            self.client.put(
                "/admin/domain/TECH/subdomain/MISSING", json={"name": "Missing"}
            ),
            404,
            "subdomain_not_found",
        )
        self.check(
            self.client.delete("/admin/domain/TECH/subdomain/MISSING"),
            404,
            "subdomain_not_found",
        )
        self.check(
            self.client.post("/admin/domain", json={"code": "BAD#CODE", "name": "Bad"}),
            422,
        )
        self.check(self.client.post("/admin/domain", json={"code": "TECH"}), 422)
        self.check(
            self.client.post(
                "/admin/domain/TECH/subdomain/AI", json={"name": "   "}
            ),
            422,
        )


class AdminRoundTests(AdminEndpointsTestCase):
    def test_create_get_and_list(self):
        self.assertEqual(self.check(self.client.get("/admin/rounds"), 200), [])
        created = self.check(self.client.post("/admin/round/1"), 201)
        self.assertEqual(
            (created["cycle"], created["number"], created["status"]), (2027, 1, "draft")
        )
        self.check(self.client.post("/admin/round/1"), 409, "round_already_exists")
        self.check(self.client.post("/admin/round/2"), 201)
        self.assertEqual(self.check(self.client.get("/admin/round/1"), 200), created)
        listed = self.check(self.client.get("/admin/rounds"), 200)
        self.assertEqual([item["number"] for item in listed], [1, 2])
        self.check(self.client.get("/admin/round/9"), 404, "round_not_found")
        self.check(self.client.get("/admin/round/0"), 422)

    def test_status_transitions(self):
        self.client.post("/admin/round/1")
        self.client.post("/admin/round/2")

        def put(number, status):
            return self.client.put(f"/admin/round/{number}", json={"status": status})

        self.check(put(1, "closed"), 409, "invalid_status_transition")
        self.check(put(1, "active"), 200)
        self.check(put(1, "active"), 200)
        self.check(put(1, "draft"), 409, "invalid_status_transition")
        self.check(put(2, "active"), 409, "another_round_active")
        self.check(put(1, "closed"), 200)
        self.check(put(1, "draft"), 409, "invalid_status_transition")
        self.check(put(2, "active"), 200)
        self.check(put(1, "active"), 409, "another_round_active")
        self.check(put(2, "closed"), 200)
        self.assertEqual(self.check(put(1, "active"), 200)["status"], "active")
        self.check(put(9, "active"), 404, "round_not_found")
        self.check(put(1, "paused"), 422)

    def test_delete(self):
        self.client.post("/admin/round/1")
        question = self.check(
            self.client.post(
                "/admin/question", json={**MCQ, "round": 1, "subdomain": "CC"}
            ),
            201,
        )
        self.check(self.client.delete("/admin/round/1"), 409, "round_has_questions")
        url = f"/admin/question/{question['id']}?round=1&subdomain=CC"
        self.check(self.client.delete(url), 204)
        self.check(self.client.delete("/admin/round/1"), 204)
        self.check(self.client.delete("/admin/round/1"), 404, "round_not_found")
        self.closed_round()
        self.check(self.client.delete("/admin/round/1"), 409, "round_not_draft")


class AdminQuestionTests(AdminEndpointsTestCase):
    def setUp(self):
        super().setUp()
        self.client.post("/admin/round/1")
        self.client.post("/admin/round/2")

    def create(self, round_=1, subdomain="CC", **changes):
        return self.client.post(
            "/admin/question",
            json={**MCQ, "round": round_, "subdomain": subdomain, **changes},
        )

    def test_create_and_get(self):
        created = self.check(self.create(), 201)
        self.assertEqual(created["correct"], "a")
        self.assertEqual(
            (created["round_number"], created["subdomain_code"]), (1, "CC")
        )
        url = f"/admin/question/{created['id']}"
        self.assertEqual(
            self.check(self.client.get(f"{url}?round=1&subdomain=CC"), 200), created
        )
        self.check(
            self.client.get(f"{url}?round=1&subdomain=WEB"), 404, "question_not_found"
        )
        self.check(self.client.get(url), 422)

    def test_create_validation(self):
        self.check(self.create(round_=9), 404, "round_not_found")
        self.check(self.create(subdomain="NOPE"), 404, "subdomain_not_found")
        self.check(self.create(correct="z"), 422)
        self.check(self.create(options={"a": "only"}), 422)
        self.check(self.create(timed=True), 422)
        self.check(self.create(type="subjective"), 422)
        self.check(self.create(question="   "), 422)
        self.check(self.create(id="mine"), 422)
        self.check(self.create(type="subjective", options=None, correct=None), 201)

    def test_list_and_filters(self):
        for round_, subdomain in ((1, "CC"), (1, "WEB"), (2, "CC")):
            self.check(self.create(round_, subdomain), 201)

        def listed(query=""):
            items = self.check(self.client.get(f"/admin/questions{query}"), 200)
            return [(item["round_number"], item["subdomain_code"]) for item in items]

        self.assertEqual(listed(), [(1, "CC"), (1, "WEB"), (2, "CC")])
        self.assertEqual(listed("?round=1"), [(1, "CC"), (1, "WEB")])
        self.assertEqual(listed("?subdomain=CC"), [(1, "CC"), (2, "CC")])
        self.assertEqual(listed("?round=2&subdomain=WEB"), [])

    def test_update(self):
        created = self.check(self.create(timed=True, time_seconds=30), 201)
        url = f"/admin/question/{created['id']}?round=1&subdomain=CC"
        updated = self.check(
            self.client.put(url, json={"type": "subjective", "question": "Why?"}), 200
        )
        self.assertEqual(updated["created_at"], created["created_at"])
        self.assertEqual(self.check(self.client.get(url), 200), updated)
        self.assertIsNone(updated["options"])
        self.assertFalse(updated["timed"])
        self.check(self.client.put(url, json={**MCQ, "correct": "z"}), 422)
        self.check(self.client.put(url, json={**MCQ, "round": 2}), 422)
        missing = "/admin/question/nope?round=1&subdomain=CC"
        self.check(self.client.put(missing, json=MCQ), 404, "question_not_found")

    def test_delete_only_in_draft(self):
        created = self.check(self.create(), 201)
        url = f"/admin/question/{created['id']}?round=1&subdomain=CC"
        missing = "/admin/question/nope?round=1&subdomain=CC"
        self.check(self.client.delete(missing), 404, "question_not_found")
        self.set_status(1, "active")
        self.check(self.client.delete(url), 409, "round_not_draft")
        self.check(self.client.get(url), 200)


class AdminResultTests(AdminEndpointsTestCase):
    def cutoff(self, value, subdomain="CC"):
        return self.client.post(
            "/admin/results/round/1/apply-cutoff",
            json={"subdomain": subdomain, "cutoff": value},
        )

    def statuses(self):
        items = self.check(self.client.get("/admin/results/round/1"), 200)
        return {item["application_id"]: item["status"] for item in items}

    def test_scores_and_cutoff_require_closed_round(self):
        self.check(self.post_score("u1-CC", 5), 404, "round_not_found")
        self.client.post("/admin/round/1")
        self.check(self.post_score("u1-CC", 5), 409, "round_not_closed")
        self.set_status(1, "active")
        self.check(self.post_score("u1-CC", 5), 409, "round_not_closed")
        self.check(self.cutoff(5), 409, "round_not_closed")

    def test_post_result_validation(self):
        self.closed_round()
        self.check(self.post_score("u1-NOPE", 5), 404, "application_not_found")
        url = "/admin/results/round/1/application/u1-CC"
        wrong_owner = self.client.post(url, json={"user_id": "u2", "score": 5})
        self.check(wrong_owner, 404, "application_not_found")
        self.check(self.post_score("u1-CC", -1), 422)
        self.check(self.post_score("u1-CC", 10000), 422)
        with_status = {"user_id": "u1", "score": 5, "status": "qualified"}
        self.check(self.client.post(url, json=with_status), 422)

    def test_leaderboard_uses_exact_scores(self):
        self.closed_round()
        for application_id, score in (("u1-CC", 8.04), ("u2-CC", 10), ("u3-CC", 8.01)):
            self.check(self.post_score(application_id, score), 200)
        items = self.check(self.client.get("/admin/results/round/1"), 200)
        self.assertEqual(
            [(item["user_id"], item["score"]) for item in items],
            [("u2", 10), ("u1", 8.04), ("u3", 8.01)],
        )
        self.assertEqual({item["status"] for item in items}, {"pending"})
        self.check(self.client.get("/admin/results/round/9"), 404, "round_not_found")

    def test_cutoff_is_inclusive_and_scoped_to_subdomain(self):
        self.closed_round()
        for application_id, score in (("u1-CC", 7), ("u2-CC", 6.9), ("u1-WEB", 1)):
            self.check(self.post_score(application_id, score), 200)
        body = self.check(self.cutoff(7), 200)
        self.assertEqual(
            (body["qualified"], body["disqualified"], body["skipped"]), (1, 1, 0)
        )
        self.assertEqual(
            self.statuses(),
            {"u1-CC": "qualified", "u2-CC": "disqualified", "u1-WEB": "pending"},
        )
        self.check(self.cutoff(5), 200)
        self.assertEqual(self.statuses()["u2-CC"], "qualified")
        self.check(self.cutoff(5, "NOPE"), 404, "subdomain_not_found")

    def test_correcting_a_score_resets_it_to_pending(self):
        self.closed_round()
        first = self.check(self.post_score("u1-CC", 3), 200)
        self.check(self.cutoff(7), 200)
        self.assertEqual(self.statuses(), {"u1-CC": "disqualified"})
        second = self.check(self.post_score("u1-CC", 9), 200)
        self.assertEqual((second["score"], second["status"]), (9, "pending"))
        self.assertEqual(second["created_at"], first["created_at"])
        self.assertEqual(self.statuses(), {"u1-CC": "pending"})

    def test_cutoff_skips_score_changed_while_running(self):
        self.closed_round()
        self.check(self.post_score("u1-CC", 3), 200)
        stale = ResultsRepository(self.db).get_latest_results_for_round(2027, 1)
        self.check(self.post_score("u1-CC", 9), 200)
        with patch.object(
            ResultsRepository, "get_latest_results_for_round", return_value=stale
        ):
            body = self.check(self.cutoff(7), 200)
        self.assertEqual((body["disqualified"], body["skipped"]), (0, 1))
        self.assertEqual(self.statuses(), {"u1-CC": "pending"})

    def test_user_results_cover_only_that_round_and_user(self):
        self.closed_round(1)
        self.closed_round(2)
        for application_id, number in (
            ("u1-CC", 1),
            ("u1-WEB", 1),
            ("u1-CC", 2),
            ("u2-CC", 1),
        ):
            self.check(self.post_score(application_id, 5, number), 200)
        url = "/admin/results/round/1/user"
        items = self.check(self.client.get(f"{url}/u1"), 200)
        self.assertEqual(len(items), 2)
        self.assertEqual({item["subdomain_code"] for item in items}, {"CC", "WEB"})
        self.assertEqual(self.check(self.client.get(f"{url}/u3"), 200), [])
        self.check(self.client.get(f"{url}/nope"), 404, "user_not_found")


if __name__ == "__main__":
    unittest.main()

"""Current-cycle candidate grouping, filters and access controls."""

from unittest.mock import patch

import test_admin_endpoints as fixtures
from app.api.admin_candidates import router
from app.api.admin_flags import router as flags_router
from app.auth.dependencies import get_token_claims
from app.db import DatabaseError
from app.db.models import Application, ApplicationStatus, User
from app.db.repository import ApplicationsRepository, UsersRepository
from test_dynamodb_integration import local_database

ROOT = "/admin/candidates"
DETAIL = f"{ROOT}/u1"
STAMPS = {"created_at": fixtures.NOW, "last_modified_at": fixtures.NOW}


class CandidateFixture(fixtures.AdminEndpointsTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.client.close)
        self.app.include_router(router)
        self.app.include_router(flags_router)
        self.users = UsersRepository(self.db)
        self.apps = ApplicationsRepository(self.db)
        self.users.update_user("u1", {"name": "Asha Kumar", "mobile_no": "9876543210"})
        self.apps.create_application(Application(
            id="old", user_id="u1", cycle=2026, domain_code="TECH", subdomain_code="CC",
            **STAMPS,
        ))

    def page(self, **params):
        return self.check(self.client.get(ROOT, params=params), 200)

    def check_directory(self):
        page = self.page(page_size=1)
        self.assertEqual((page["total"], page["total_pages"]), (3, 3))
        first, = page["items"]
        self.assertEqual((first["user_id"], first["cycle"]), ("u1", 2027))
        self.assertEqual(first["user"]["name"], "Asha Kumar")
        self.assertNotIn("firebase_uid", str(page))
        self.assertEqual([a["id"] for a in first["applications"]], ["u1-CC", "u1-WEB"])
        self.assertEqual(self.check(self.client.get(DETAIL), 200), first)
        self.assertEqual(self.page(page_size=1, page=2)["items"][0]["user_id"], "u2")
        self.assertEqual(self.page(page_size=1, page=4)["items"], [])
        self.apps.update_application_status("u1", 2027, "u1-CC", ApplicationStatus.ACCEPTED)
        self.assertEqual(self.page(status="accepted", subdomain="WEB")["total"], 0)
        for query in (
            {"domain": "TECH", "subdomain": "CC", "status": "accepted", "q": "asha"},
            {"q": "u1-cc"},
            {"status": "accepted"},
        ):
            row, = self.page(**query)["items"]
            self.assertEqual([a["id"] for a in row["applications"]], ["u1-CC"])
        self.check(self.client.put("/admin/flags", json={"current_cycle": 2026}), 200)
        past, = self.page()["items"]
        self.assertEqual([a["id"] for a in past["applications"]], ["old"])
        self.assertEqual(self.check(self.client.get(DETAIL), 200), past)


class CandidateTests(CandidateFixture):
    def test_group_before_pagination_and_filter_the_same_application(self):
        self.check_directory()

    def test_search_profiles_and_batch_reads(self):
        for query in (" ASHA ", "25bce2340", "u1@VITSTUDENT", "987654"):
            row, = self.page(q=query)["items"]
            self.assertEqual(len(row["applications"]), 2)
        with patch.object(self.db, "batch_get", wraps=self.db.batch_get) as batch:
            self.page(page_size=2)
            batch.assert_called_once()

    def test_preloaded_and_missing_profiles(self):
        self.users.create_user(User(
            id="preload", name="New Student", email="new@vitstudent.ac.in",
            reg_no="25BCE9876", **STAMPS,
        ))
        self.assertEqual(self.page(q="New Student")["total"], 0)
        profile = self.check(self.client.get(f"{ROOT}/preload"), 200)
        self.assertEqual(profile["applications"], [])
        self.assertEqual(profile["user"]["name"], "New Student")
        self.db.delete_item("USER#u1", "PROFILE")
        orphan, = self.page(q="u1")["items"]
        self.assertIsNone(orphan["user"])
        self.assertEqual(len(orphan["applications"]), 2)
        self.assertEqual(self.check(self.client.get(DETAIL), 200), orphan)
        self.check(self.client.get(f"{ROOT}/missing"), 404, "user_not_found")

    def test_validation_and_unavailable_database(self):
        for query in ("page=0", "page_size=101", "status=pending", "subdomain=", "domain=%20"):
            self.check(self.client.get(f"{ROOT}?{query}"), 422)
        self.check(self.client.get(f"{ROOT}/%20"), 422)
        with patch.object(self.db, "batch_get", side_effect=DatabaseError("private")):
            self.check(self.client.get(ROOT), 503, "database_unavailable")

    def test_requires_admin_for_both_endpoints(self):
        self.uid = "u1"
        for path in (ROOT, DETAIL):
            self.check(self.client.get(path), 403, "not_listed")
        del self.app.dependency_overrides[get_token_claims]
        for path in (ROOT, DETAIL):
            self.check(self.client.get(path), 401, "missing_token")


class CandidateDynamoTests(CandidateFixture):
    def setUp(self):
        db = self.enterContext(local_database())
        with patch.object(fixtures, "ConditionalDatabase", return_value=db):
            super().setUp()

    def test_candidate_directory_with_dynamodb_local(self):
        self.check_directory()

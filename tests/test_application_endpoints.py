"""Application routes tested through FastAPI and the real repository classes."""

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.auth.dependencies import get_current_user
from app.config import Settings, get_settings
from app.db import DatabaseError
from app.db.models import Application, Domain, Subdomain, User
from app.db.repository import ApplicationsRepository, DomainsRepository
from app.dependencies import get_database
from app.main import create_app
from test_round_endpoints import InMemoryTestDatabase


NOW = datetime.now(timezone.utc)






class ApplicationEndpointsTests(unittest.TestCase):
    def setUp(self):
        self.db = InMemoryTestDatabase()
        self.settings = Settings(current_cycle=2027, enrollment_open=True,
                                 domain_selection_enabled=True, published_rounds="")
        self.user = User(id="u1", username="student", name="Student", reg_no="25BCE2349",
                         email="student@vitstudent.ac.in", mobile_no="9876543210",
                         created_at=NOW, last_modified_at=NOW)
        self.app = create_app()
        self.app.dependency_overrides[get_database] = lambda: self.db
        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(self.app)
        self.apps = ApplicationsRepository(self.db)
        domains = DomainsRepository(self.db)
        domains.create_domain(Domain(code="TECH", name="Tech", created_at=NOW, last_modified_at=NOW))
        domains.create_subdomain(Subdomain(domain_code="TECH", code="WEB", name="Web",
                                           created_at=NOW, last_modified_at=NOW))

    def seed_application(self, id="app-1", user_id="u1", cycle=2027):
        return self.apps.create_application(Application(
            id=id, user_id=user_id, cycle=cycle, domain_code="TECH", subdomain_code="WEB",
            created_at=NOW, last_modified_at=NOW,
        ))

    def test_creation_and_duplicate(self):
        response = self.client.post("/application", json={"domain": "TECH", "subdomain": "WEB"})
        self.assertEqual(response.status_code, 201, response.text)
        saved = self.apps.get_application("u1", 2027, response.json()["id"])
        self.assertEqual(saved.user_id, "u1")
        self.assertEqual(response.json()["status"], "in_progress")
        self.assertEqual(self.client.post("/application", json={"domain": "TECH", "subdomain": "WEB"}).status_code, 409)

    def test_selection_flags_and_catalog(self):
        payload = {"domain": "TECH", "subdomain": "WEB"}
        self.settings.enrollment_open = False
        self.assertEqual(self.client.post("/application", json=payload).status_code, 403)
        self.settings.enrollment_open = True
        self.settings.domain_selection_enabled = False
        self.assertEqual(self.client.post("/application", json=payload).status_code, 403)
        self.settings.domain_selection_enabled = True
        for payload in ({"domain": "OTHER", "subdomain": "WEB"}, {"domain": "TECH", "subdomain": "OTHER"}):
            self.assertEqual(self.client.post("/application", json=payload).status_code, 400)

    def test_no_client_identity_or_cycle_override(self):
        for extra in ({"user_id": "u2"}, {"cycle": 2026}, {"status": "accepted"}):
            response = self.client.post("/application", json={"domain": "TECH", "subdomain": "WEB", **extra})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.post("/application", json={"domain": " ", "subdomain": "WEB"}).status_code, 422)

    def test_list_only_owned_applications_across_cycles(self):
        first = self.seed_application()
        self.seed_application("other", "u2")
        old = self.seed_application("old", cycle=2026)
        response = self.client.get("/application")
        self.assertEqual(response.status_code, 200)
        self.assertEqual({a["id"] for a in response.json()}, {first.id, old.id})


    def test_authentication_required(self):
        self.app.dependency_overrides.pop(get_current_user)
        self.assertEqual(self.client.get("/application").status_code, 401)
        self.assertEqual(self.client.post("/application", json={"domain": "TECH", "subdomain": "WEB"}).status_code, 401)

    def test_database_failure_is_503(self):
        with patch.object(self.apps.__class__, "get_applications_from_user", side_effect=DatabaseError("offline")):
            self.assertEqual(self.client.get("/application").status_code, 503)














if __name__ == "__main__":
    unittest.main()

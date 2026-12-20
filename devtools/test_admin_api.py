"""Offline smoke test for the local admin entrypoint."""

import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db.models.app_flags import AppFlags
from app.dependencies import get_database
from devtools import admin_api


class AdminApiSmokeTest(unittest.TestCase):
    def test_admin_session_and_catalog(self):
        app = admin_api.app
        settings = Settings(_env_file=None, allowed_email_domains="vitstudent.ac.in")
        now = datetime.now(timezone.utc)
        flags = AppFlags(
            current_cycle=2030, published_rounds="", quiz_grace_seconds=15,
            enrollment_open=False, domain_selection_enabled=True,
            created_at=now, last_modified_at=now,
        )
        claims = {
            "uid": "demo",
            "auth_time": 1700000000,
            "email": "demo@vitstudent.ac.in",
            "email_verified": True,
            "firebase": {"sign_in_provider": "google.com"},
        }
        db = Mock(PK="PK", SK="SK")
        db.query.return_value = []
        db.scan.return_value = []
        db.get_item.return_value = {
            "PK": "ADMIN#demo",
            "SK": "PROFILE",
            "name": "Demo Admin",
            "email": claims["email"],
            "created_at": now,
            "last_modified_at": now,
        }
        overrides = {get_settings: lambda: settings, get_database: lambda: db}
        with (
            patch.dict(app.dependency_overrides, overrides),
            patch("app.main.init_firebase") as init,
            patch("app.db.repository.ConfigRepository.get_app_flags", return_value=flags),
            patch("app.auth.dependencies.verify_id_token", return_value=claims),
            TestClient(app) as client,
        ):
            init.assert_called_once()
            config = client.get("/config").json()
            self.assertEqual(config["current_cycle"], 2030)
            self.assertFalse(config["flags"]["enrollment_open"])
            self.assertEqual(client.get("/admin/domains").status_code, 401)
            self.assertEqual(client.get("/dashboard").status_code, 404)
            client.headers["Authorization"] = "Bearer local-test-token"
            self.assertEqual(client.post("/admin/login").json()["status"], "registered")
            account = client.get("/admin/me").json()["user"]
            self.assertEqual((account["id"], account["role"]), ("demo", "admin"))
            self.assertEqual(client.get("/admin/flags").status_code, 200)
            self.assertEqual(client.get("/admin/admins").status_code, 403)
            self.assertEqual(client.put("/admin/flags", json={"enrollment_open": True}).status_code, 403)
            self.assertEqual(client.get("/admin/counts").json(), {"students": 0, "admins": 0})
            for resource in ("domains", "rounds", "questions"):
                with self.subTest(resource=resource):
                    self.assertEqual(client.get(f"/admin/{resource}").json(), [])

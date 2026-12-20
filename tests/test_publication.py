"""Check publication, scoring, and cutoffs against the same set of round records."""

from unittest.mock import patch

from app.api.admin_flags import router as flags_router
from app.db import ConditionFailedError, DatabaseError
from app.db.repository import ConfigRepository, RoundsRepository
import test_admin_endpoints as fixtures
from test_dynamodb_integration import local_database

FLAGS = "/admin/flags"


class PublicationFixture(fixtures.AdminEndpointsTestCase):
    def setUp(self):
        super().setUp()
        self.app.include_router(flags_router)
        self.addCleanup(self.client.close)

    def cutoff(self, code="CC"):
        return self.client.post(
            "/admin/results/round/1/apply-cutoff", json={"subdomain": code, "cutoff": 7}
        )

    def publish(self, numbers, version=None):
        headers = {"If-Match": version} if version else {}
        return self.client.put(FLAGS, json={"published_rounds": numbers}, headers=headers)

    def flags(self):
        return self.check(self.client.get(FLAGS), 200)

    def publication_flow(self):
        self.check(self.publish([1]), 404, "round_not_found")
        self.check(self.client.post("/admin/round/1"), 201)
        self.check(self.publish([1]), 409, "round_not_closed")
        self.set_status(1, "active")
        self.check(self.publish([1]), 409, "round_not_closed")
        self.set_status(1, "closed")
        self.check(self.publish([1]), 409, "round_has_no_results")
        self.check(self.post_score("u1-CC", 8), 200)
        self.check(self.post_score("u1-WEB", 6), 200)
        self.check(self.cutoff(), 200)
        decided, pending = self.check(self.client.get("/admin/results/round/1"), 200)
        self.assertEqual((decided["status"], decided["cutoff"]), ("qualified", 7))
        self.assertIsNone(pending["cutoff"])
        self.assertEqual(self.check(self.post_score("u1-CC", 8), 200), decided)
        self.check(self.publish([1]), 409, "round_has_pending_results")
        self.check(self.cutoff("WEB"), 200)
        self.check(self.publish([1, 99]), 404, "round_not_found")
        self.assertEqual(self.flags()["published_rounds"], "")
        saved = self.check(self.publish([1], "initial"), 200)
        self.assertEqual(self.flags(), saved)
        self.check(self.post_score("u1-CC", 2), 409, "round_published")
        self.check(self.post_score("u2-CC", 5), 409, "round_published")
        self.check(self.cutoff(), 409, "round_published")
        self.check(self.client.put("/admin/round/1", json={"status": "active"}), 409, "round_published")
        self.check(self.publish([], "initial"), 409, "flags_changed")
        self.assertEqual(self.flags()["published_rounds"], "1")
        self.check(self.publish([], saved["last_modified_at"]), 200)
        self.check(self.publish([1], saved["last_modified_at"]), 409, "flags_changed")
        corrected = self.check(self.post_score("u1-CC", 2), 200)
        self.assertEqual((corrected["status"], corrected["cutoff"]), ("pending", None))
        self.check(self.publish([1]), 409, "round_has_pending_results")
        self.assertEqual(self.check(self.cutoff(), 200)["disqualified"], 1)
        self.check(self.publish([1]), 200)
        self.check(self.client.put(FLAGS, json={
            "current_cycle": 2028, "published_rounds": [1],
        }), 409, "change_cycle_before_publishing")
        current = self.flags()
        saved = self.check(self.client.put(FLAGS, json={
            "current_cycle": 2028, "quiz_grace_seconds": 0, "domain_selection_enabled": False,
        }, headers={"If-Match": current["last_modified_at"]}), 200)
        self.assertEqual(saved["current_cycle"], 2028)
        self.assertEqual(saved["published_rounds"], "")
        self.assertEqual(self.flags(), saved)
        self.check(self.publish([1]), 404, "round_not_found")


class PublicationTests(PublicationFixture):
    def test_entire_workflow(self):
        self.publication_flow()

    def test_score_change_between_review_and_publish_aborts_transaction(self):
        self.closed_round()
        self.check(self.post_score("u1-CC", 8), 200)
        self.check(self.cutoff(), 200)
        original = ConfigRepository.save_checked_flags

        def score_first(repo, *args):
            self.check(self.post_score("u1-CC", 1), 200)
            return original(repo, *args)

        with patch.object(ConfigRepository, "save_checked_flags", score_first):
            self.check(self.publish([1]), 409, "flags_changed")
        self.assertEqual(self.flags()["published_rounds"], "")
        self.check(self.publish([1]), 409, "round_has_pending_results")

    def test_concurrent_publication_blocks_validated_score_write(self):
        self.closed_round()
        self.check(self.post_score("u1-CC", 8), 200)
        self.check(self.cutoff(), 200)
        original = RoundsRepository.save_review

        def publish_first(repo, *args, **kwargs):
            self.check(self.publish([1]), 200)
            return original(repo, *args, **kwargs)

        with patch.object(RoundsRepository, "save_review", publish_first):
            self.check(self.post_score("u1-CC", 3), 409, "round_changed")
        result, = self.check(self.client.get("/admin/results/round/1"), 200)
        self.assertEqual((result["score"], result["status"]), (8, "qualified"))

    def test_interrupted_recalculation_requires_retry_before_publication(self):
        self.closed_round()
        self.check(self.post_score("u1-CC", 8), 200)
        self.check(self.cutoff(), 200)
        with patch.object(fixtures.ResultsRepository, "update_result_status", side_effect=DatabaseError()):
            self.check(self.cutoff(), 503)
        self.check(self.publish([1]), 409)
        self.check(self.cutoff("WEB"), 409)
        self.check(self.cutoff(), 200)
        self.check(self.publish([1]), 200)

    def test_partial_cutoff_cannot_publish_old_final_decisions(self):
        self.closed_round()
        self.check(self.post_score("u1-CC", 8), 200)
        self.check(self.cutoff(), 200)
        with patch.object(fixtures.ResultsRepository, "update_result_status", side_effect=ConditionFailedError()):
            self.assertEqual(self.check(self.cutoff(), 200)["skipped"], 1)
        self.check(self.publish([1]), 409)
        self.check(self.cutoff(), 200)
        self.check(self.publish([1]), 200)


class PublicationDynamoTests(PublicationFixture):
    def setUp(self):
        db = self.enterContext(local_database())
        with patch.object(fixtures, "ConditionalDatabase", return_value=db):
            super().setUp()

    def test_atomic_publication_flow_on_dynamodb_local(self):
        self.publication_flow()

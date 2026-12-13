"""Repository behavior against a small in-memory Database substitute."""

import unittest
from datetime import datetime, timezone

from app.db import ConditionFailedError, Database
from app.db.models import Domain, ResultStatus, Round, RoundResult, RoundStatus, Subdomain
from app.db.repository import DomainsRepository, ResultsRepository, RoundsRepository


NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


class MemoryDatabase:
    PK = "PK"
    SK = "SK"
    to_dynamo = staticmethod(Database.to_dynamo)
    from_dynamo = staticmethod(Database.from_dynamo)

    def __init__(self):
        self.items = {}

    def put_item(self, item, overwrite=True, condition=None):
        key = (item[self.PK], item[self.SK])
        if (not overwrite and key in self.items) or (condition is not None and key not in self.items):
            raise ConditionFailedError("Condition check failed")
        self.items[key] = self.to_dynamo(item)

    def get_item(self, pk, sk):
        item = self.items.get((pk, sk))
        return self.from_dynamo(item) if item is not None else None

    def query(self, pk, sk_begins_with=None, filter_condition=None):
        items = [
            item
            for (item_pk, item_sk), item in sorted(self.items.items())
            if item_pk == pk and (sk_begins_with is None or item_sk.startswith(sk_begins_with))
        ]
        if filter_condition is not None:
            # The only filtered query under test selects active rounds.
            items = [item for item in items if item.get("status") == "active"]
        return self.from_dynamo(items)


class RoundsRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDatabase()
        self.repo = RoundsRepository(self.db)

    def test_round_lookup_and_active_round(self):
        draft = Round(cycle=2027, number=1, created_at=NOW, last_modified_at=NOW)
        active = Round(cycle=2027, number=2, status=RoundStatus.ACTIVE, created_at=NOW, last_modified_at=NOW)
        self.repo.create_round(draft)
        self.repo.create_round(active)

        self.assertEqual(self.repo.get_round(2027, 1), draft)
        self.assertEqual(self.repo.get_rounds(2027), [draft, active])
        self.assertEqual(self.repo.get_active_round(2027), active)
        self.assertIsNone(self.repo.get_active_round(2028))
        with self.assertRaises(ConditionFailedError):
            self.repo.create_round(draft)

        second_active = draft.model_copy(update={"status": RoundStatus.ACTIVE})
        self.repo.update_round(second_active)
        with self.assertRaises(ValueError):
            self.repo.get_active_round(2027)

    def test_update_requires_existing_round(self):
        round_ = Round(cycle=2027, number=1, created_at=NOW, last_modified_at=NOW)
        with self.assertRaises(ConditionFailedError):
            self.repo.update_round(round_)


class ResultsRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDatabase()
        self.repo = ResultsRepository(self.db)

    def test_results_by_round_and_application(self):
        rounds = RoundsRepository(self.db)
        for number in (1, 2):
            rounds.create_round(Round(cycle=2027, number=number, created_at=NOW, last_modified_at=NOW))
        first = RoundResult(cycle=2027, round_number=1, application_id="a1", score=2.5,
                            status=ResultStatus.QUALIFIED, created_at=NOW, last_modified_at=NOW)
        second = RoundResult(cycle=2027, round_number=2, application_id="a1", score=3,
                             status=ResultStatus.DISQUALIFIED, created_at=NOW, last_modified_at=NOW)
        other = first.model_copy(update={"application_id": "a2"})
        for result in (first, second, other):
            self.repo.create_result(result)

        self.assertEqual(self.repo.get_result(2027, 1, "a1"), first)
        self.assertEqual(self.repo.get_results_for_round(2027, 1), [first, other])
        self.assertEqual(self.repo.get_results_for_application(2027, "a1"), [first, second])
        self.assertEqual(self.repo.get_results_for_application(2027, "missing"), [])
        with self.assertRaises(ConditionFailedError):
            self.repo.create_result(first)

    def test_update_requires_existing_result(self):
        result = RoundResult(cycle=2027, round_number=1, application_id="a1", score=0,
                             status=ResultStatus.DISQUALIFIED, created_at=NOW, last_modified_at=NOW)
        with self.assertRaises(ConditionFailedError):
            self.repo.update_result(result)

    def test_user_results_and_leaderboard(self):
        rounds = RoundsRepository(self.db)
        for cycle in (2026, 2027):
            for number in (1, 2):
                rounds.create_round(Round(cycle=cycle, number=number, created_at=NOW, last_modified_at=NOW))
        expected = []
        for cycle, app_id, user_id, score in (
            (2026, "a1", "u1", 2), (2027, "a2", "u1", 4),
            (2027, "a3", "u1", 8), (2027, "a4", "u2", 8),
        ):
            self.db.put_item({"PK": f"USER#{user_id}", "SK": f"CYCLE#{cycle}#APPL#{app_id}"})
            result = RoundResult(cycle=cycle, round_number=1, application_id=app_id,
                                 score=score, status=ResultStatus.QUALIFIED,
                                 created_at=NOW, last_modified_at=NOW)
            self.repo.create_result(result)
            if user_id == "u1":
                expected.append(result)
        self.assertEqual(self.repo.get_results_from_user("u1"), expected)
        self.assertEqual(self.repo.get_results_from_user("u1", 2027), expected[1:])
        self.assertEqual(self.repo.get_results_from_user("missing"), [])
        self.assertEqual(self.repo.get_results_from_user("u1", 2028), [])
        self.assertEqual(
            [r.application_id for r in self.repo.get_results_for_round(2027, 1)],
            ["a3", "a4", "a2"],
        )
        with self.assertRaises(ValueError):
            self.repo.get_results_from_user("")


class DomainsRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDatabase()
        self.repo = DomainsRepository(self.db)

    def test_domains_and_subdomains(self):
        tech = Domain(code="TECH", name="Technology", created_at=NOW, last_modified_at=NOW)
        design = Domain(code="DESIGN", name="Design", created_at=NOW, last_modified_at=NOW)
        web = Subdomain(domain_code="TECH", code="WEB", name="Web", created_at=NOW, last_modified_at=NOW)
        ui = Subdomain(domain_code="DESIGN", code="UI", name="UI", created_at=NOW, last_modified_at=NOW)
        for domain in (tech, design):
            self.repo.create_domain(domain)
        for subdomain in (web, ui):
            self.repo.create_subdomain(subdomain)

        self.assertEqual(self.repo.get_domain("TECH"), tech)
        self.assertEqual(self.repo.get_domains(), [design, tech])
        self.assertEqual(self.repo.get_subdomain("TECH", "WEB"), web)
        self.assertEqual(self.repo.get_subdomains("TECH"), [web])
        self.assertEqual(self.repo.get_subdomains(), [ui, web])
        with self.assertRaises(ConditionFailedError):
            self.repo.create_subdomain(web)

        renamed = web.model_copy(update={"name": "Web Development"})
        self.repo.update_subdomain(renamed)
        self.assertEqual(self.repo.get_subdomain("TECH", "WEB"), renamed)

    def test_update_requires_existing_domain(self):
        domain = Domain(code="TECH", name="Technology", created_at=NOW, last_modified_at=NOW)
        with self.assertRaises(ConditionFailedError):
            self.repo.update_domain(domain)


if __name__ == "__main__":
    unittest.main()

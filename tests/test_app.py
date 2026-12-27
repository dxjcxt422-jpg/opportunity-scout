import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Opportunity, Profile, score  # noqa: E402


class ScoreTests(unittest.TestCase):
    def test_free_relevant_contest_scores_well(self):
        item = Opportunity(
            title="Student web contest",
            url="https://example.com",
            prize_usd=1000,
            deadline="2027-01-10",
            entry_fee_usd=0,
            eligibility="college students",
            effort_hours=12,
            skills="Python, web apps",
            source="test",
        )
        result = score(item, Profile(), today=date(2026, 12, 28))
        self.assertGreaterEqual(result["score"], 65)
        self.assertEqual(result["verdict"], "Pursue")

    def test_paid_entry_is_penalised(self):
        item = Opportunity(
            title="Micro bounty",
            url="https://example.com",
            prize_usd=17,
            deadline="2026-12-30",
            entry_fee_usd=1.75,
            eligibility="open",
            effort_hours=6,
            skills="Python",
            source="test",
        )
        result = score(item, Profile(), today=date(2026, 12, 28))
        self.assertEqual(result["verdict"], "Skip")
        self.assertTrue(any("entry fee" in warning for warning in result["warnings"]))

    def test_unknown_deadline_is_not_treated_as_passed(self):
        item = Opportunity(
            title="New student contest",
            url="https://example.com/new",
            prize_usd=500,
            deadline="",
            entry_fee_usd=-1,
            eligibility="student; verify on official page",
            effort_hours=16,
            skills="Python, web apps",
            source="Tavily via Sprites connector",
        )
        result = score(item, Profile(), today=date(2026, 12, 28))
        self.assertIsNone(result["days_left"])
        self.assertIn("deadline not verified yet", result["warnings"])
        self.assertNotIn("deadline has passed", result["warnings"])


if __name__ == "__main__":
    unittest.main()

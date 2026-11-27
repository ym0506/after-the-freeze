"""What-if versions of the example case, each changing one fact."""

import unittest
from pathlib import Path

import relate

from atf.allocate import RULES, check_result
from atf.build import build, case_statements
from atf.case import load_case
from atf.queries import reaches, spread_reach
from atf.variants import b_paid_earlier, x_not_emptied, y_frozen_earlier

STORY = Path(__file__).resolve().parent.parent / "cases" / "story"
M = 1_000_000


class Variants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.story = load_case(STORY)

    def _check(self, case):
        results = build(case, None)
        for rule in RULES:
            check_result(case, results[rule])
        return results

    def test_b_paid_earlier(self):
        case = b_paid_earlier(self.story)
        r = self._check(case)
        db = relate.connect(":memory:")
        for s in case_statements(case):
            db.execute(s)
        spread_reach(db)
        self.assertIn("B", reaches(db, "Y"))  # B now has a route into Y
        db.close()
        # The two traced rules disagree: the oldest money (A's) leaves X first under
        # first in, first out, but B's money rides along under the rolling share.
        self.assertNotIn("B", r["traced_fifo"].shares["Y"])
        self.assertEqual(r["traced_rolling"].shares["Y"]["B"], 3_157_895)

    def test_x_not_emptied(self):
        case = x_not_emptied(self.story)
        self.assertEqual(case.accounts["X"].frozen_balance, 22 * M)
        r = self._check(case)
        self.assertEqual(r["traced_rolling"].victim_total("E"), 5_947_368)
        # Under first in, first out, E's money is the oldest everywhere it goes, so it is
        # the first to leave each account and ends up cashed out of Z.
        self.assertEqual(r["traced_fifo"].victim_total("E"), 0)
        out = [c for c in r["traced_fifo"].carried if c.victim == "E" and c.dst == "WALLET-1"]
        self.assertEqual(sum(c.amount for c in out), 7 * M)

    def test_y_frozen_earlier(self):
        case = y_frozen_earlier(self.story)
        self.assertNotIn("Z", case.accounts)
        self.assertEqual(case.accounts["Y"].frozen_balance, 38 * M)
        r = self._check(case)
        # Freeze times differ, so the cap across accounts is applied in freeze order:
        # Y (10:28) is settled first and pays A 22.8M; X then pays A only the 7.2M A is
        # still owed, and the rest of X goes to the others.
        self.assertEqual(r["linked_ratio"].shares["Y"]["A"], 22_800_000)
        self.assertEqual(r["linked_ratio"].shares["X"]["A"], 7_200_000)
        self.assertEqual(r["linked_ratio"].victim_total("A"), 30 * M)


if __name__ == "__main__":
    unittest.main()

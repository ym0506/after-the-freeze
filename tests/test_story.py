"""The five-victim story case, checked against numbers worked out by hand."""

import tempfile
import unittest
from pathlib import Path

import relate

from atf.allocate import paid_without_traced_money
from atf.build import build
from atf.case import CaseError, check_case, load_case
from atf.queries import cashed_out, money_paths, reached_by, share

STORY = Path(__file__).resolve().parent.parent / "cases" / "story"
M = 1_000_000


class StoryCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case(STORY)
        cls.tmp = tempfile.TemporaryDirectory()
        store = Path(cls.tmp.name) / "story.rl"
        cls.results = build(cls.case, store)
        cls.db = relate.connect(str(store))

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.tmp.cleanup()

    def test_money_adds_up(self):
        self.assertEqual(sum(a.frozen_balance for a in self.case.accounts.values()), 45 * M)
        self.assertEqual(sum(v.loss for v in self.case.victims.values()), 60 * M)

    # Reach: the time-ordered path query on the graph.

    def test_b_arrived_after_x_moved_to_y(self):
        # B paid X at 10:20; X sent money on to Y at 10:10. None of B's money can be in Y.
        self.assertNotIn("B", reached_by(self.db, "Y"))

    def test_time_respecting_reach(self):
        self.assertEqual(sorted(reached_by(self.db, "X")), ["A", "B", "C", "E"])
        self.assertEqual(sorted(reached_by(self.db, "Y")), ["A", "C", "D", "E"])
        self.assertEqual(sorted(reached_by(self.db, "Z")), ["A", "C", "D", "E"])

    def test_e_reaches_y_by_time_alone(self):
        # E paid X at 09:00, before X->Y at 10:10, so a time-only check lets E in,
        # even though X was emptied to zero at 09:20.
        self.assertIn("E", reached_by(self.db, "Y"))

    # Splits.

    def test_case_ratio_pays_b_and_e_from_y(self):
        y = self.results["case_ratio"].shares["Y"]
        self.assertEqual(y["B"], 3 * M)
        self.assertEqual(y["E"], 2_100_000)

    def test_linked_ratio_drops_b_but_keeps_e(self):
        y = self.results["linked_ratio"].shares["Y"]
        self.assertNotIn("B", y)
        self.assertEqual(y["E"], 2_520_000)

    def test_traced_rules_drop_both(self):
        for rule in ("traced_fifo", "traced_rolling"):
            r = self.results[rule]
            for acc in ("X", "Y", "Z"):
                self.assertNotIn("E", r.shares[acc], (rule, acc))
            self.assertNotIn("B", r.shares["Y"], rule)
            self.assertNotIn("B", r.shares["Z"], rule)

    def test_fifo_by_hand(self):
        r = self.results["traced_fifo"]
        self.assertEqual(r.shares["X"], {"B": 10 * M, "C": 5 * M})
        self.assertEqual(r.shares["Y"], {"A": 10 * M, "D": 8 * M})
        self.assertEqual(r.shares["Z"], {"A": 12 * M})

    def test_rolling_by_hand(self):
        r = self.results["traced_rolling"]
        # X keeps 5/35 of A and C after paying 30M on to Y, then B adds 10M.
        # 30M * 5/35 = 4,285,714.28..; 5M * 5/35 = 714,285.71..; the spare won goes to C.
        self.assertEqual(r.shares["X"], {"A": 4_285_714, "B": 10 * M, "C": 714_286})
        self.assertEqual(sum(r.shares["Y"].values()), 18 * M)
        self.assertEqual(sum(r.shares["Z"].values()), 12 * M)

    def test_paid_without_traced_money(self):
        # Under the case-wide ratio, 12.25M of the 45M frozen goes to a victim who has
        # no money in that account once the money is traced.
        won = paid_without_traced_money(self.case, self.results["case_ratio"], self.results["traced_rolling"])
        self.assertEqual(won, 12_250_000)

    # The graph holds the answers, not just the inputs.

    def test_claims_in_graph_match_python(self):
        for rule, r in self.results.items():
            for acc, shares in r.shares.items():
                for victim, won in shares.items():
                    self.assertEqual(share(self.db, victim, acc, rule), won, (rule, acc, victim))

    def test_money_path_for_a_into_z(self):
        paths = money_paths(self.db, "A", "Z", "traced_fifo")
        self.assertEqual([p["path"] for p in paths], [["A", "X", "Y", "Z"]])
        self.assertEqual(paths[0]["carried"], [30 * M, 20 * M])

    def test_e_money_left_at_the_atm(self):
        out = cashed_out(self.db, "E", "traced_fifo")
        self.assertEqual([(o["account"], o["cashout"], o["amount"]) for o in out], [("X", "ATM-1", 7 * M)])


class SameTimestamp(unittest.TestCase):
    """V pays X at 10:05, and X sends 15M on to Y in the same minute, after V's payment
    in input order. The replay and the Cypher reach must agree that V's money can be in Y."""

    def test_payment_then_transfer_in_the_same_minute(self):
        from datetime import datetime

        from atf.build import case_statements
        from atf.case import Account, Case, Event, Victim
        from atf.queries import reaches, spread_reach

        t = lambda hhmm: datetime.fromisoformat(f"2026-11-02T{hhmm}:00+09:00")
        events = [
            Event(0, t("10:00"), "SENT", "W", "X", 10 * M),
            Event(1, t("10:05"), "SENT", "V", "X", 10 * M),
            Event(2, t("10:05"), "MOVED", "X", "Y", 15 * M),
        ]
        accounts = {"X": Account("X", "bank", t("11:00"), 5 * M), "Y": Account("Y", "bank", t("11:00"), 15 * M)}
        case = Case("same-time", {"W": Victim("W", 10 * M), "V": Victim("V", 10 * M)}, accounts, events)
        check_case(case)
        results = build(case, None)

        db = relate.connect(":memory:")
        for s in case_statements(case):
            db.execute(s)
        spread_reach(db)
        self.assertEqual(sorted(reaches(db, "Y")), ["V", "W"])
        self.assertEqual(sorted(reached_by(db, "Y")), ["V", "W"])
        db.close()
        # FIFO moves W's 10M and 5M of V's; the rolling share moves half of each.
        self.assertEqual(results["traced_fifo"].shares["Y"], {"V": 5 * M, "W": 10 * M})
        self.assertEqual(results["traced_rolling"].shares["Y"], {"V": 7_500_000, "W": 7_500_000})
        self.assertEqual(results["linked_ratio"].unallocated["Y"], 0)

    def test_events_out_of_order_are_refused(self):
        case = load_case(STORY)
        with self.assertRaises(CaseError):
            check_case(case.__class__(case.name, case.victims, case.accounts, list(reversed(case.events))))


class CaseChecks(unittest.TestCase):
    def test_wrong_frozen_balance_is_refused(self):
        case = load_case(STORY)
        bad = case.accounts["Y"].__class__("Y", "bank", case.accounts["Y"].frozen_at, 1)
        accounts = dict(case.accounts, Y=bad)
        with self.assertRaises(CaseError):
            check_case(case.__class__(case.name, case.victims, accounts, case.events))


if __name__ == "__main__":
    unittest.main()

"""Randomized synthetic cases: every rule must keep the same promises on every case."""

import unittest

import relate

from atf.allocate import RULES, check_result
from atf.build import build, case_statements
from atf.generate import Shape, generate
from atf.queries import reached_by, reaches, spread_reach

SEEDS = range(40)
SMALL = Shape(victims=12, tiers=3, per_tier=3, crypto_accounts=2, minutes=120)
TINY = Shape(victims=6, tiers=2, per_tier=2, crypto_accounts=1, minutes=60)


def _graph(case):
    db = relate.connect(":memory:")
    for s in case_statements(case):
        db.execute(s)
    return db


class RandomCases(unittest.TestCase):
    def test_invariants_hold(self):
        for seed in SEEDS:
            case = generate(seed, SMALL)
            results = build(case, None)
            for rule in RULES:
                with self.subTest(seed=seed, rule=rule):
                    check_result(case, results[rule])

    def test_two_cypher_reach_methods_agree(self):
        # Spreading the earliest arrival time and listing every route must give the
        # same set of victims per account. Route listing is slow, so tiny cases only.
        for seed in range(12):
            case = generate(seed, TINY)
            db = _graph(case)
            spread_reach(db)
            for acc in case.accounts:
                with self.subTest(seed=seed, account=acc):
                    self.assertEqual(sorted(reaches(db, acc)), sorted(reached_by(db, acc)))
            db.close()

    def test_traced_money_only_where_reach_allows(self):
        # The replay (Python) and the reach spread (Cypher on Relate) are written
        # independently. Wherever the replay finds a victim's money, the graph must
        # say that victim's money can be there.
        for seed in SEEDS:
            case = generate(seed, SMALL)
            db = _graph(case)
            spread_reach(db)
            results = build(case, None)
            for acc in case.accounts:
                reached = set(reaches(db, acc))
                for rule in ("traced_fifo", "traced_rolling"):
                    with self.subTest(seed=seed, account=acc, rule=rule):
                        self.assertLessEqual(set(results[rule].shares[acc]), reached)
            db.close()

    def test_cap_and_left_over_branches(self):
        # With no withdrawals nothing drains away, so most frozen balances exceed what
        # the linked victims lost: the statutory "each gets their own loss" branch,
        # the cap across accounts and the left-over remainder all run here.
        rich = Shape(victims=12, tiers=3, per_tier=3, crypto_accounts=2, minutes=120, withdraw_prob=0.0)
        left_over_seen = 0
        for seed in range(30):
            case = generate(seed, rich)
            results = build(case, None)
            for rule in RULES:
                with self.subTest(seed=seed, rule=rule):
                    check_result(case, results[rule])
            left_over_seen += sum(1 for w in results["linked_ratio"].unallocated.values() if w)
        self.assertGreater(left_over_seen, 0, "the left-over branch never ran")

    def test_holder_money(self):
        # Half the accounts start with the holder's own money. Every rule must still add
        # up and reconcile, and the traced rules must never give that money to a victim.
        mixed = Shape(victims=12, tiers=3, per_tier=3, crypto_accounts=2, minutes=120, opening_prob=0.5)
        left_seen = 0
        for seed in range(30):
            case = generate(seed, mixed)
            results = build(case, None)
            for rule in RULES:
                with self.subTest(seed=seed, rule=rule):
                    check_result(case, results[rule])
            for rule in ("traced_fifo", "traced_rolling"):
                left_seen += sum(1 for w in results[rule].unallocated.values() if w)
        self.assertGreater(left_seen, 0, "no holder money was left over in any case")

    def test_graph_reconciles_every_account(self):
        # Read back from Relate: for each traced rule, account and victim, money sent in
        # plus CARRIED in minus CARRIED out equals the CLAIMS share.
        recon = """
        MATCH (a:Account), (v:Victim)
        OPTIONAL MATCH (v)-[s:SENT]->(a)
        WITH a, v, coalesce(sum(s.amount), 0) AS sent
        OPTIONAL MATCH ()-[i:CARRIED {rule: $rule, victim: v.id}]->(a)
        WITH a, v, sent, coalesce(sum(i.amount), 0) AS carried_in
        OPTIONAL MATCH (a)-[o:CARRIED {rule: $rule, victim: v.id}]->()
        WITH a, v, sent, carried_in, coalesce(sum(o.amount), 0) AS carried_out
        OPTIONAL MATCH (v)-[c:CLAIMS {rule: $rule}]->(a)
        WITH a.id AS account, v.id AS victim, sent + carried_in - carried_out AS expected, coalesce(c.amount, 0) AS share
        WHERE expected <> share
        RETURN account, victim, expected, share
        """
        for seed in range(10):
            case = generate(seed, SMALL)
            db = relate.connect(":memory:")
            from atf.build import result_statements
            from atf.allocate import allocate_all
            for s in case_statements(case):
                db.execute(s)
            spread_reach(db)
            results = allocate_all(case, {a: sorted(reaches(db, a)) for a in case.accounts})
            for s in result_statements(case, results):
                db.execute(s)
            for rule in ("traced_fifo", "traced_rolling"):
                with self.subTest(seed=seed, rule=rule):
                    self.assertEqual(list(db.execute(recon, {"rule": rule})), [])
            db.close()

    def test_same_input_same_output(self):
        for seed in (3, 11, 29):
            a = build(generate(seed, SMALL), None)
            b = build(generate(seed, SMALL), None)
            for rule in RULES:
                self.assertEqual(a[rule].shares, b[rule].shares, (seed, rule))
                self.assertEqual(a[rule].unallocated, b[rule].unallocated, (seed, rule))


if __name__ == "__main__":
    unittest.main()

"""Synthetic networks where several scams share cash-out accounts."""

import unittest

from atf.allocate import RULES, check_result
from atf.build import build
from atf.network import NetShape, generate_network, network_figures


class Networks(unittest.TestCase):
    def test_every_rule_holds_on_networks(self):
        for seed in range(5):
            case = generate_network(seed)
            results = build(case, None)
            for rule in RULES:
                with self.subTest(seed=seed, rule=rule):
                    check_result(case, results[rule])

    def test_no_sharing_means_no_shared_accounts(self):
        # With share_prob 0 every scam keeps to its own accounts, so no frozen account
        # can be reached by victims of two scams and nothing is promised twice.
        for seed in range(5):
            f = network_figures(generate_network(seed, NetShape(share_prob=0.0)))
            self.assertEqual(f["share_in_accounts_reached_by_several_scams"], 0.0)
            self.assertEqual(f["promised_beyond_frozen"], 0.0)

    def test_sharing_shows_up(self):
        shared = [network_figures(generate_network(seed, NetShape(share_prob=0.5)))["share_in_accounts_reached_by_several_scams"] for seed in range(5)]
        self.assertGreater(max(shared), 0.0)


class SettlementUnits(unittest.TestCase):
    def _units(self, case):
        import relate

        from atf.build import case_statements
        from atf.queries import reaches, spread_reach, spread_units, units

        db = relate.connect(":memory:")
        for s in case_statements(case):
            db.execute(s)
        spread_reach(db)
        spread_units(db)
        found = units(db)
        reached = {a: set(reaches(db, a)) for a in case.accounts}
        db.close()
        return found, reached

    def test_cypher_units_match_union_find(self):
        # Union-find over frozen accounts linked by a shared victim, written independently in Python.
        for seed in range(6):
            case = generate_network(seed, NetShape(share_prob=0.15))
            found, reached = self._units(case)
            frozen = [a for a, acc in case.accounts.items() if acc.frozen_balance > 0]
            parent = {a: a for a in frozen}

            def root(a):
                while parent[a] != a:
                    parent[a] = parent[parent[a]]
                    a = parent[a]
                return a

            for i, a in enumerate(frozen):
                for b in frozen[i + 1:]:
                    if reached[a] & reached[b]:
                        parent[root(a)] = root(b)
            groups = {}
            for a in frozen:
                groups.setdefault(root(a), set()).add(a)
            with self.subTest(seed=seed):
                self.assertEqual(sorted(sorted(g) for g in groups.values()), sorted(sorted(u["accounts"]) for u in found))

    def test_no_sharing_keeps_each_scam_in_its_own_units(self):
        for seed in range(5):
            found, _ = self._units(generate_network(seed, NetShape(share_prob=0.0)))
            with self.subTest(seed=seed):
                self.assertTrue(all(len(u["scams"]) <= 1 for u in found))

    def test_settling_accounts_alone_can_pay_beyond_loss(self):
        # With nothing withdrawn, frozen balances often cover the linked victims' losses,
        # so each account on its own pays them in full (Art. 10(2)(2)) and a victim
        # linked to two such accounts is paid twice. Settling by unit does not.
        worst = max(
            network_figures(generate_network(seed, NetShape(share_prob=0.3, withdraw_prob=0.0)))["paid_beyond_loss_if_settled_one_account_at_a_time"]
            for seed in range(5)
        )
        self.assertGreater(worst, 0.0)
        for seed in range(5):
            case = generate_network(seed, NetShape(share_prob=0.3, withdraw_prob=0.0))
            results = build(case, None)
            for v in case.victims.values():
                self.assertLessEqual(results["linked_ratio"].victim_total(v.id), v.loss)


if __name__ == "__main__":
    unittest.main()

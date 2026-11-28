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


if __name__ == "__main__":
    unittest.main()

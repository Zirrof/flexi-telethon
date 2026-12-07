import copy
import unittest

from flexi import config
from flexi.engine import RateCard, RateCardError
from flexi.exchange import TOKENS, ExchangeContext, QuoteError, build_quote


def ctx(remaining=None, wallet=0, restricted=0, cap=10_000):
    remaining = remaining or {}
    allowed = config.POLICY["restricted_tiers_allowed"]
    return ExchangeContext(
        remaining=lambda fid: remaining.get(fid, 0),
        spendable=lambda tier: wallet + (restricted if tier in allowed else 0),
        cap_remaining=cap,
    )


class RateCardTest(unittest.TestCase):
    def setUp(self):
        self.card = RateCard.default()

    def test_anchor_is_one_token(self):
        r = self.card.rate("local_min")
        self.assertEqual((r.sell, r.buy), (1, 1))

    def test_international_vs_local(self):
        self.assertEqual(self.card.rate("intl_min").sell, 6)
        self.assertEqual(self.card.matrix()["rows"]["intl_min"]["local_min"]["mid"], 6.0)

    def test_margin_guard_holds_for_every_feature(self):
        for fid in self.card.order:
            r = self.card.rate(fid)
            cost = self.card.feature(fid)["cost"]
            self.assertLessEqual(cost / r.sell, self.card.max_cost_per_token + 1e-9, fid)

    def test_guard_raises_costly_features(self):
        roaming = self.card.rate("roaming")
        self.assertTrue(roaming.guarded)
        self.assertGreater(roaming.sell, roaming.value_rate)

    def test_buy_never_below_sell_and_green_is_free(self):
        for fid in self.card.order:
            r = self.card.rate(fid)
            self.assertGreaterEqual(r.buy, r.sell)
            if r.tier == "green":
                self.assertEqual(r.buy, r.sell)

    def test_matrix_is_reciprocal(self):
        rows = self.card.matrix()["rows"]
        for a in self.card.order:
            for b in self.card.order:
                self.assertAlmostEqual(rows[a][b]["mid"] * rows[b][a]["mid"], 1.0, places=3)
                self.assertLessEqual(rows[a][b]["effective"], rows[a][b]["mid"])

    def test_guard_below_anchor_cost_rejected(self):
        with self.assertRaises(RateCardError):
            RateCard(copy.deepcopy(config.FEATURES), 0.01)

    def test_lower_guard_reprices(self):
        tight = RateCard(copy.deepcopy(config.FEATURES), 0.03)
        self.assertGreater(tight.rate("intl_min").sell, self.card.rate("intl_min").sell)


class QuoteTest(unittest.TestCase):
    def setUp(self):
        self.card = RateCard.default()

    def test_local_to_international(self):
        q = build_quote(self.card, ctx({"local_min": 500}), "local_min", 175, "intl_min", 25)
        self.assertEqual(q["kind"], "swap")
        self.assertEqual(q["tokens"]["from_source"], 175)
        self.assertEqual(q["tokens"]["to_wallet"], 0)
        self.assertEqual(q["tokens"]["spread"], 25)

    def test_auto_units_leaves_change_in_wallet(self):
        q = build_quote(self.card, ctx({"local_min": 500}), "local_min", 100, "intl_min")
        self.assertEqual(q["to"]["units"], 14)        # 100 // 7
        self.assertEqual(q["tokens"]["to_wallet"], 2)  # 100 - 98

    def test_wallet_tops_up_gap(self):
        q = build_quote(self.card, ctx({"streaming": 1}, wallet=50), "streaming", 1, "roaming", 1)
        self.assertEqual(q["tokens"]["from_wallet"], 15)

    def test_bonus_tokens_cannot_fund_costly_features(self):
        with self.assertRaises(QuoteError) as e:
            build_quote(self.card, ctx({"streaming": 1}, restricted=100), "streaming", 1, "roaming", 1)
        self.assertEqual(e.exception.code, "insufficient_tokens")
        q = build_quote(self.card, ctx({}, restricted=100), TOKENS, None, "voucher", 2)
        self.assertEqual(q["tokens"]["from_wallet"], 80)

    def test_cannot_convert_more_than_remaining(self):
        with self.assertRaises(QuoteError) as e:
            build_quote(self.card, ctx({"data": 3.6}), "data", 4, TOKENS)
        self.assertEqual(e.exception.code, "insufficient_allowance")

    def test_monthly_cap(self):
        with self.assertRaises(QuoteError) as e:
            build_quote(self.card, ctx({"local_min": 500}, cap=100), "local_min", 101, TOKENS)
        self.assertEqual(e.exception.code, "cap_exceeded")

    def test_rejects_same_feature_and_bad_amounts(self):
        for args in [("data", 1, "data"), ("data", 0, TOKENS), ("data", 1.5, TOKENS), ("data", "x", TOKENS)]:
            with self.assertRaises(QuoteError):
                build_quote(self.card, ctx({"data": 10}), *args)

    def test_economics_two_views(self):
        q = build_quote(self.card, ctx({"intl_min": 60}), "intl_min", 60, "voucher", 9)
        p = q["economics"]["provider"]
        self.assertEqual(p["fulfilment_cost_sar"], 4.5)
        self.assertEqual(p["perceived_to_cost"], 20.0)
        self.assertEqual(q["economics"]["customer"]["fee_tokens"], 0)


if __name__ == "__main__":
    unittest.main()

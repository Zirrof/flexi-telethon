import unittest
from datetime import datetime

from flexi import invoices
from flexi.pricing import UNL, PricingError, RateCard, tiered


class PricingTest(unittest.TestCase):
    def setUp(self):
        self.card = RateCard.default()

    def test_plan_lines_add_up(self):
        q = self.card.price_plan({"data_gb": 21, "local_min": 200, "intl_min": 0})
        amounts = {l["id"]: l["amount"] for l in q["lines"]}
        self.assertEqual(amounts, {"base": 29.0, "data_gb": 41.5, "local_min": 4.0, "flexi_fee": 5.75})
        self.assertEqual(q["total"], 80.25)
        self.assertEqual(q["subtotal"], 74.5)  # plan before the Flexi fee
        self.assertNotIn("vat", q)

    def test_tiers(self):
        self.assertEqual(tiered(self.card["data"]["tiers"], 10), 2500)
        self.assertEqual(tiered(self.card["data"]["tiers"], 11), 2650)
        self.assertEqual(self.card.resource_price("local_min", 1500), 2500)
        q = self.card.price_plan({"data_gb": 10, "local_min": 0, "intl_min": 150})
        self.assertEqual(q["total"], 29 + 25 + 22.5 + 5.75)

    def test_plan_validation(self):
        bad = [
            {"data_gb": 0, "local_min": 0, "intl_min": 0},           # below 1 GB
            {"data_gb": 5, "local_min": 120, "intl_min": 0},         # minutes not on a 50 step
            {"data_gb": 101, "local_min": 0, "intl_min": 0},         # above max
            {"data_gb": UNL, "local_min": 0, "intl_min": 0},         # unlimited is a top-up only
            {"data_gb": "5", "local_min": 0, "intl_min": 0},
        ]
        for spec in bad:
            with self.assertRaises(PricingError, msg=spec):
                self.card.price_plan(spec)

    def test_topup_price_and_rules(self):
        q = self.card.price_topup({"data_gb": 3})
        self.assertEqual([l["amount"] for l in q["lines"]], [7.5, 5.0])
        self.assertEqual(q["total"], 12.5)
        with self.assertRaises(PricingError):
            self.card.price_topup({})
        with self.assertRaises(PricingError):
            self.card.price_topup({"local_min": 30})  # not a 50 step

    def test_unlimited_data_is_a_topup_priced_for_the_days_left(self):
        q = self.card.price_topup({"data_gb": UNL}, days_left=14)
        self.assertEqual([l["amount"] for l in q["lines"]], [149.5, 5.0])
        self.assertEqual(self.card.price_topup({"data_gb": UNL}, days_left=28)["total"], 304.0)
        with self.assertRaises(PricingError):
            self.card.price_topup({"data_gb": UNL}, days_left=10, data_unl_active=True)
        with self.assertRaises(PricingError):
            self.card.price_topup({"data_gb": 2}, days_left=10, data_unl_active=True)
        # other items can still be topped up while data is unlimited
        self.assertEqual(self.card.price_topup({"local_min": 100}, data_unl_active=True)["total"], 7.0)

    def test_rate_card_rejects_cheap_unlimited(self):
        raw = dict(self.card.raw, topup_unit=dict(self.card["topup_unit"], data_unl=10000))
        with self.assertRaises(PricingError):
            RateCard(raw)


class InvoiceTest(unittest.TestCase):
    def test_invoice_and_economics(self):
        q = RateCard.default().price_plan({"data_gb": 21, "local_min": 200, "intl_min": 0})
        member = {"id": "x", "name": "اختبار", "phone": "05X"}
        inv = invoices.build("WM-2026-001001", "subscription", member, q, datetime(2026, 12, 9, 10), 1)
        self.assertEqual((inv["title"], inv["total"]), ("فاتورة", 80.25))
        for key in ("vat", "net", "qr"):
            self.assertNotIn(key, inv)
        e = inv["economics"]
        self.assertEqual((e["fees"], e["platform"]), (5.75, 1.73))
        self.assertAlmostEqual(e["operator"] + e["platform"], e["total"])


if __name__ == "__main__":
    unittest.main()

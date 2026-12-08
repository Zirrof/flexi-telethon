from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flexi import conversion, config
from flexi.service import BadRequest, FlexiService
from tests.personas import PERSONAS


FIXTURES = Path(__file__).with_name("conversion_fixtures")
NOW = datetime(2026, 12, 8, 12)
SPEC = {"data_gb": 21, "local_min": 200, "intl_min": 0}


class CalculatorTest(unittest.TestCase):
    def test_every_reference_quote_matches(self):
        samples = json.loads((FIXTURES / "sample_quotes.json").read_text(encoding="utf-8"))
        self.assertEqual(len(samples), 36)
        for name, expected in samples.items():
            with self.subTest(name=name):
                quote = conversion.quote({
                    **expected, "sourceQuantity": expected["exact"]["sourceQuantity"],
                    "sourceTariffVersion": expected["tariffVersion"], "sourceOrigin": "flexi_paid",
                    "membershipPaidForCycle": True, "availableQuantity": "10000",
                    "sourceExpiresAt": expected["expiresAt"], "asOf": "2026-12-07T12:00:00Z",
                })
                self.assertEqual(quote, expected)

    def test_local_matrix_matches_exact_ratios(self):
        document = json.loads((FIXTURES / "local_conversion_matrix.json").read_text(encoding="utf-8"))
        self.assertEqual(document["tariffVersion"], conversion.TARIFF["version"])
        net = 1 - conversion.fraction(conversion.TARIFF["switch_fee"])
        for source, targets in document["matrix"].items():
            for target, ratio in targets.items():
                self.assertEqual(conversion.resolve(source)["price"] * net / conversion.resolve(target)["price"],
                                 conversion.fraction(ratio))

    def test_every_configured_country_uses_the_master_tier_prices(self):
        tariff = conversion.TARIFF
        policy = tariff["country_tier_policy"]
        self.assertEqual(len(tariff["country_tiers"]), 249)
        for country, record in tariff["country_tiers"].items():
            multiplier = conversion.fraction(policy["tiers"][record["tier"]]["multiplier"])
            for service, key in (("INTL_MIN", "international_base_price_ex_vat"),
                                 ("ROAMING_DATA", "roaming_base_price_ex_vat")):
                priced = conversion.resolve(service, country)
                self.assertEqual(priced["price"], conversion.fraction(policy[key]) * multiplier)
                self.assertEqual(priced["country"], country)

    def test_inverse_uses_smallest_source_step(self):
        request = {
            "tariffVersion": conversion.TARIFF["version"], "sourceTariffVersion": conversion.TARIFF["version"],
            "sourceOrigin": "flexi_paid", "membershipPaidForCycle": True, "sourceId": "DATA_GENERAL",
            "targetId": "LOCAL_MIN", "targetQuantity": "100", "availableQuantity": "100",
            "sourceExpiresAt": "2027-01-01T00:00:00Z", "asOf": "2026-12-07T12:00:00Z",
        }
        quoted = conversion.quote(request, inverse=True)
        debit = conversion.fraction(quoted["exact"]["sourceQuantity"])
        for amount, covers in ((debit, True), (debit - Fraction(1, 1000), False)):
            budget = conversion.quote(dict(request, sourceQuantity=conversion.exact(amount)))
            self.assertEqual(conversion.fraction(budget["exact"]["targetQuantity"]) >= 100, covers)


class ConversionTest(unittest.TestCase):
    def setUp(self):
        self.svc = FlexiService(clock=lambda: NOW, personas=PERSONAS)
        self.svc.subscribe("reem", SPEC)
        self.body = {"sourceId": "DATA_GENERAL", "targetId": "LOCAL_MIN", "units": 10000}

    def test_atomically_moves_allowances_and_replays_once(self):
        self.svc.advance(1)
        before = self.svc.account("reem")
        offered = self.svc.quote_conversion("reem", self.body)
        self.assertEqual(self.svc.account("reem"), before)
        quote_id, quote = offered["quoteId"], offered["quote"]
        stale = self.svc.quote_conversion("reem", self.body)["quoteId"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.svc.convert("reem", quote_id), range(2)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["conversion"], quote)
        sub = results[0]["account"]["subscription"]
        self.assertEqual([r.get("conversion_units") for r in sub["resources"]], [10150, 19852, None])
        self.assertEqual(sub["spend"], before["subscription"]["spend"])
        self.assertEqual(len(self.svc.invoices("reem")), 1)
        self.assertEqual(self.svc.store.conversions("reem", 1), [quote])
        self.assertGreater(conversion.fraction(quote["exact"]["customerRoundingCreditSAR"]), 0)
        with self.assertRaisesRegex(BadRequest, "تغيّر رصيدك"):
            self.svc.convert("reem", stale)
        with self.assertRaises(BadRequest) as error:
            self.svc.convert("fahad", quote_id)
        self.assertEqual(error.exception.code, "INVALID_CONVERSION_QUOTE")

    def test_scoped_credit_stays_separate_and_expires_with_cycle(self):
        for country in ("GB", "US"):
            quote_id = self.svc.quote_conversion(
                "reem", dict(self.body, targetId="INTL_MIN", units=1000, countryCode=country))["quoteId"]
            account = self.svc.convert("reem", quote_id)["account"]
        sub = account["subscription"]
        self.assertEqual(sub["resources"][2]["available"], 0)
        self.assertEqual({row["country"] for row in sub["conversion_balances"]}, {"GB", "US"})
        unconfirmed = self.svc.quote_conversion("reem", self.body)["quoteId"]
        self.svc.advance(28)
        sub = self.svc.account("reem")["subscription"]
        self.assertEqual(sub["resources"][0]["available"], 21)
        self.assertEqual(sub["conversion_balances"], [])
        with self.assertRaises(BadRequest) as error:
            self.svc.convert("reem", unconfirmed)
        self.assertEqual(error.exception.code, "STALE_CONVERSION_QUOTE")

    def test_converted_local_balances_can_be_converted_again_exactly(self):
        quote_id = self.svc.quote_conversion(
            "reem", dict(self.body, targetId="DATA_SOCIAL"))["quoteId"]
        self.svc.convert("reem", quote_id)
        options = self.svc.conversion_options("reem")
        social = next(item for item in options["sources"] if item["id"] == "DATA_SOCIAL")
        quote_id = self.svc.quote_conversion("reem", {
            "sourceId": "DATA_SOCIAL", "targetId": "LOCAL_SMS", "units": social["available"],
        })["quoteId"]
        sub = self.svc.convert("reem", quote_id)["account"]["subscription"]
        self.assertEqual([row["service"] for row in sub["conversion_balances"]], ["LOCAL_SMS"])

    def test_usage_and_competing_confirmations_cannot_spend_the_same_units(self):
        first = self.svc.quote_conversion("reem", dict(self.body, units=20500))["quoteId"]
        second = self.svc.quote_conversion("reem", dict(self.body, units=2000))["quoteId"]
        self.svc.convert("reem", first)
        with self.assertRaises(BadRequest) as error:
            self.svc.convert("reem", second)
        self.assertEqual(error.exception.code, "INSUFFICIENT_REMAINING_ALLOWANCE")
        self.svc.advance(3)
        gauge = self.svc.account("reem")["subscription"]["resources"][0]
        self.assertEqual((gauge["used"], gauge["remaining"], gauge["conversion_units"]), (0.5, 0.0, 0))

    def test_invalid_selections_and_unavailable_allowances_never_debit(self):
        self.svc.advance(14)
        before = self.svc.account("reem")
        cases = [
            ({"units": 10000}, "INSUFFICIENT_REMAINING_ALLOWANCE"),
            ({"units": 0}, "QUANTITY_MUST_BE_POSITIVE"),
            ({"units": 1.5}, "QUANTITY_MUST_BE_POSITIVE"),
            ({"targetId": "DATA_GENERAL"}, "SAME_SERVICE"),
            ({"targetId": "INTL_MIN"}, "SELECT_FOREIGN_COUNTRY"),
            ({"targetId": "INTL_MIN", "countryCode": "SA"}, "SELECT_FOREIGN_COUNTRY"),
            ({"targetId": "ROAMING_DATA", "countryCode": "ZZ"}, "COUNTRY_PRICE_UNAVAILABLE"),
            ({"sourceId": "INTL_MIN"}, "SOURCE_IS_INTO_ONLY"),
            ({"sourceId": "LOCAL_SMS"}, "SOURCE_NOT_ELIGIBLE"),
            ({"targetId": "LOCAL_SMS", "units": 1}, "BELOW_MINIMUM_TARGET_QUANTITY"),
        ]
        for patch, code in cases:
            with self.subTest(patch=patch), self.assertRaises(BadRequest) as error:
                self.svc.quote_conversion("reem", dict(self.body, **patch))
            self.assertEqual(error.exception.code, code)
        self.assertEqual(self.svc.account("reem"), before)
        self.svc.topup("reem", {"data_gb": "unl"})
        sources = self.svc.conversion_options("reem")["sources"]
        self.assertNotIn("DATA_GENERAL", {row["id"] for row in sources})
        with self.assertRaises(BadRequest) as error:
            self.svc.quote_conversion("reem", dict(self.body, units=1000))
        self.assertEqual(error.exception.code, "SOURCE_NOT_ELIGIBLE")

    def test_fee_update_preserves_other_prices_custom_overrides_and_paid_invoices(self):
        with TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "flexi.db")
            old = FlexiService(path, clock=lambda: NOW, personas=PERSONAS)
            legacy = dict(config.RATE_CARD, flexi_fee=575, topup_fee=625)
            old.store.put_setting("rate_card", legacy)
            old.store.put_setting("fee_defaults_v8", False)
            paid = old.subscribe("reem", SPEC)["invoice"]
            old.store.conn.close()
            svc = FlexiService(path, clock=lambda: NOW, personas=PERSONAS)
            with closing(svc.store.conn):
                self.assertEqual(svc.card().raw, dict(legacy, flexi_fee=2000))
                self.assertEqual(svc.invoice(paid["number"]), paid)
                self.assertEqual(svc.overview()["unit_economics"]["flexi_fee"], 20)
                self.assertEqual(svc.overview()["unit_economics"]["topup_fee"], 6.25)
